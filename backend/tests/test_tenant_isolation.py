from decimal import Decimal

import pytest

from apps.catalog.models import Product
from apps.inventory.models import StockMovement
from apps.inventory.services import record_stock_movement


@pytest.mark.django_db
class TestTenantIsolation:
    def test_cross_tenant_product_read_update_delete_returns_404(
        self, make_auth_client, alpha_users, beta_catalog
    ):
        client = make_auth_client(alpha_users["admin"])
        beta_prod_id = beta_catalog["product"].id

        assert client.get(f"/api/v1/products/{beta_prod_id}/").status_code == 404
        assert (
            client.patch(f"/api/v1/products/{beta_prod_id}/", {"name": "Hacked"}, format="json").status_code
            == 404
        )
        assert client.delete(f"/api/v1/products/{beta_prod_id}/").status_code == 404
        assert Product.objects.get(pk=beta_prod_id).name == "Beta Secret Widget"

    def test_cross_tenant_warehouse_supplier_user_and_stock_idor(
        self, make_auth_client, alpha_users, beta_users, beta_catalog
    ):
        client = make_auth_client(alpha_users["admin"])

        assert client.get(f"/api/v1/warehouses/{beta_catalog['wh1'].id}/").status_code == 404
        assert client.get(f"/api/v1/warehouses/{beta_catalog['wh1'].id}/stock/").status_code == 404
        assert (
            client.patch(
                f"/api/v1/suppliers/{beta_catalog['supplier'].id}/",
                {"name": "Pwned"},
                format="json",
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"/api/v1/users/{beta_users['admin'].id}/",
                {"is_active": False},
                format="json",
            ).status_code
            == 404
        )
        beta_users["admin"].refresh_from_db()
        assert beta_users["admin"].is_active is True

    def test_fk_injection_on_stock_movement_rejected(
        self, make_auth_client, alpha_users, alpha_catalog, beta_catalog
    ):
        client = make_auth_client(alpha_users["admin"])

        # Cross-tenant product
        resp1 = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(beta_catalog["product"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "5",
                "unit_cost": "10.00",
            },
            format="json",
        )
        assert resp1.status_code == 400

        # Cross-tenant warehouse
        resp2 = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(alpha_catalog["product"].id),
                "to_warehouse": str(beta_catalog["wh1"].id),
                "quantity": "5",
                "unit_cost": "10.00",
            },
            format="json",
        )
        assert resp2.status_code == 400

        # Cross-tenant transfer destination
        resp3 = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "TRANSFER",
                "product": str(alpha_catalog["product"].id),
                "from_warehouse": str(alpha_catalog["wh1"].id),
                "to_warehouse": str(beta_catalog["wh1"].id),
                "quantity": "1",
            },
            format="json",
        )
        assert resp3.status_code == 400

        # Cross-tenant supplier
        resp4 = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(alpha_catalog["product"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "supplier": str(beta_catalog["supplier"].id),
                "quantity": "5",
                "unit_cost": "10.00",
            },
            format="json",
        )
        assert resp4.status_code == 400
        assert StockMovement.objects.count() == 0

    def test_query_filter_and_payload_tenant_override_cannot_leak(
        self, make_auth_client, alpha_users, beta_users, beta_catalog, tenant_b
    ):
        # Seed movement in Tenant B
        record_stock_movement(
            tenant=tenant_b,
            user=beta_users["admin"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=beta_catalog["product"],
            to_warehouse=beta_catalog["wh1"],
            quantity=Decimal("10"),
            unit_cost=Decimal("50.00"),
        )

        client = make_auth_client(alpha_users["admin"])
        # Filter leak attempts
        prod_list = client.get(f"/api/v1/products/?tenant={tenant_b.id}").json()
        assert all(item["name"] != "Beta Secret Widget" for item in prod_list["results"])

        mov_list = client.get(f"/api/v1/stock-movements/?to_warehouse={beta_catalog['wh1'].id}")
        assert mov_list.status_code in (200, 400)
        if mov_list.status_code == 200:
            assert mov_list.json()["count"] == 0

        # Reports & audit logs isolated
        val_report = client.get("/api/v1/reports/valuation/").json()
        assert val_report["total_inventory_value"] == "0.00"
        audit_logs = client.get("/api/v1/audit-logs/").json()
        assert audit_logs["count"] == 0

        # Payload tenant override ignored
        create_resp = client.post(
            "/api/v1/products/",
            {
                "tenant": str(tenant_b.id),
                "sku": "OVR-01",
                "name": "Tenant A Product",
                "cost_price": "5.00",
                "selling_price": "10.00",
            },
            format="json",
        )
        assert create_resp.status_code == 201
        created = Product.objects.get(pk=create_resp.json()["id"])
        assert created.tenant_id == alpha_users["admin"].tenant_id

    def test_sku_unique_per_tenant_only_and_case_normalized(
        self, make_auth_client, alpha_users, alpha_catalog, beta_catalog
    ):
        assert alpha_catalog["product"].sku == beta_catalog["product"].sku == "SKU-100"

        client = make_auth_client(alpha_users["admin"])
        dup_resp = client.post(
            "/api/v1/products/",
            {
                "sku": "sku-100",
                "name": "Duplicate SKU",
                "cost_price": "1.00",
                "selling_price": "2.00",
            },
            format="json",
        )
        assert dup_resp.status_code == 400
