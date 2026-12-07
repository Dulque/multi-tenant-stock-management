from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import connections
from rest_framework.exceptions import ValidationError

from apps.catalog.models import Product
from apps.inventory.models import StockLevel, StockMovement
from apps.inventory.services import record_stock_movement


@pytest.mark.django_db
class TestInventoryLedgerAndWAC:
    def test_ledger_immutability_at_api_and_model_level(
        self, make_auth_client, alpha_users, alpha_catalog
    ):
        client = make_auth_client(alpha_users["manager"])
        res = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(alpha_catalog["product"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "10",
                "unit_cost": "10.00",
            },
            format="json",
        )
        assert res.status_code == 201
        mov_id = res.json()["id"]

        assert (
            client.patch(f"/api/v1/stock-movements/{mov_id}/", {"quantity": "99"}, format="json").status_code
            == 405
        )
        assert client.delete(f"/api/v1/stock-movements/{mov_id}/").status_code == 405

        mov = StockMovement.objects.get(pk=mov_id)
        mov.quantity = Decimal("99")
        with pytest.raises(ValueError):
            mov.save()
        with pytest.raises(ValueError):
            mov.delete()

    def test_negative_stock_rejection_and_tenant_toggle(
        self, make_auth_client, alpha_users, alpha_catalog, tenant_a
    ):
        manager_client = make_auth_client(alpha_users["manager"])
        admin_client = make_auth_client(alpha_users["admin"])

        manager_client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(alpha_catalog["product"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "5",
                "unit_cost": "10.00",
            },
            format="json",
        )

        # Exceeds stock while allow_negative_stock=False
        fail_sale = manager_client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "SALE_OUT",
                "product": str(alpha_catalog["product"].id),
                "from_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "6",
            },
            format="json",
        )
        assert fail_sale.status_code == 400

        # Toggle allow_negative_stock=True
        toggle = admin_client.patch(
            "/api/v1/tenant/settings/", {"allow_negative_stock": True}, format="json"
        )
        assert toggle.status_code == 200

        ok_sale = manager_client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "SALE_OUT",
                "product": str(alpha_catalog["product"].id),
                "from_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "8",
            },
            format="json",
        )
        assert ok_sale.status_code == 201
        lvl = StockLevel.objects.get(product=alpha_catalog["product"], warehouse=alpha_catalog["wh1"])
        assert lvl.quantity == Decimal("-3.0000")

        # Purchase from negative stock (-3 + 10 = 7) safely resets WAC to new cost without negative division
        ok_buy = manager_client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "PURCHASE_IN",
                "product": str(alpha_catalog["product"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "10",
                "unit_cost": "25.00",
            },
            format="json",
        )
        assert ok_buy.status_code == 201
        lvl.refresh_from_db()
        assert lvl.quantity == Decimal("7.0000")
        assert lvl.average_cost == Decimal("25.0000")

    def test_transfer_atomicity_and_rollback_on_failure(
        self, make_auth_client, alpha_users, alpha_catalog, tenant_a
    ):
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=alpha_catalog["product"],
            to_warehouse=alpha_catalog["wh1"],
            quantity=Decimal("10"),
            unit_cost=Decimal("15.00"),
        )

        # Self-transfer rejected
        client = make_auth_client(alpha_users["manager"])
        self_tr = client.post(
            "/api/v1/stock-movements/",
            {
                "movement_type": "TRANSFER",
                "product": str(alpha_catalog["product"].id),
                "from_warehouse": str(alpha_catalog["wh1"].id),
                "to_warehouse": str(alpha_catalog["wh1"].id),
                "quantity": "2",
            },
            format="json",
        )
        assert self_tr.status_code == 400

        # Mid-flight crash during StockMovement.objects.create rolls back StockLevel deduction
        with patch.object(StockMovement.objects, "create", side_effect=RuntimeError("Simulated DB failure")):
            with pytest.raises(RuntimeError):
                record_stock_movement(
                    tenant=tenant_a,
                    user=alpha_users["manager"],
                    movement_type=StockMovement.MovementType.TRANSFER,
                    product=alpha_catalog["product"],
                    from_warehouse=alpha_catalog["wh1"],
                    to_warehouse=alpha_catalog["wh2"],
                    quantity=Decimal("4"),
                )

        wh1_lvl = StockLevel.objects.get(product=alpha_catalog["product"], warehouse=alpha_catalog["wh1"])
        assert wh1_lvl.quantity == Decimal("10.0000")
        assert not StockLevel.objects.filter(
            product=alpha_catalog["product"], warehouse=alpha_catalog["wh2"]
        ).exists()

    def test_wac_valuation_and_low_stock_reports_math(
        self, make_auth_client, alpha_users, alpha_catalog, tenant_a
    ):
        p1 = alpha_catalog["product"]  # reorder_level = 5
        p2 = Product.objects.create(
            tenant=tenant_a,
            sku="ZERO-MV-01",
            name="Zero Movement Product",
            cost_price=Decimal("5.00"),
            selling_price=Decimal("10.00"),
            reorder_level=Decimal("5.0000"),
        )
        p3 = Product.objects.create(
            tenant=tenant_a,
            sku="INACTIVE-01",
            name="Inactive Product",
            cost_price=Decimal("5.00"),
            selling_price=Decimal("10.00"),
            reorder_level=Decimal("5.0000"),
            is_active=False,
        )

        # Buy 10 @ 10.00, then 10 @ 20.00 -> WAC = 15.00
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=p1,
            to_warehouse=alpha_catalog["wh1"],
            quantity=Decimal("10"),
            unit_cost=Decimal("10.00"),
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=p1,
            to_warehouse=alpha_catalog["wh1"],
            quantity=Decimal("10"),
            unit_cost=Decimal("20.00"),
        )
        # Transfer 5 to wh2, then sell 10 from wh1 -> total remaining = 10 (5 in wh1, 5 in wh2)
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.TRANSFER,
            product=p1,
            from_warehouse=alpha_catalog["wh1"],
            to_warehouse=alpha_catalog["wh2"],
            quantity=Decimal("5"),
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.SALE_OUT,
            product=p1,
            from_warehouse=alpha_catalog["wh1"],
            quantity=Decimal("10"),
        )

        client = make_auth_client(alpha_users["manager"])
        val = client.get("/api/v1/reports/valuation/").json()
        assert val["total_inventory_value"] == "150.00"
        assert val["results"][0]["weighted_average_cost"] == "15.0000"

        # p1 total = 10 > reorder 5 (not low stock), p2 total = 0 <= 5 (low stock), p3 inactive (excluded)
        low = client.get("/api/v1/reports/low-stock/").json()
        low_skus = [item["sku"] for item in low["results"]]
        assert "ZERO-MV-01" in low_skus
        assert p1.sku not in low_skus
        assert p3.sku not in low_skus

        # Exact boundary: sell 5 from wh2 -> p1 total = 5 == reorder_level 5 -> now low stock!
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.SALE_OUT,
            product=p1,
            from_warehouse=alpha_catalog["wh2"],
            quantity=Decimal("5"),
        )
        low_after = client.get("/api/v1/reports/low-stock/").json()
        assert p1.sku in [item["sku"] for item in low_after["results"]]

        # Stock summary per warehouse
        summary = client.get("/api/v1/reports/stock-summary/").json()
        assert len(summary["results"]) == 2

        # Movement history report + inverted date rejection
        bad_dates = client.get("/api/v1/reports/movements/?start_date=2026-12-10&end_date=2026-12-01")
        assert bad_dates.status_code == 400
        good_hist = client.get("/api/v1/reports/movements/?movement_type=TRANSFER").json()
        assert good_hist["count"] == 1

    def test_adjustment_return_zero_cost_and_audit_log_completeness(
        self, make_auth_client, alpha_users, alpha_catalog, tenant_a
    ):
        from apps.audit.models import AuditLog

        p1 = alpha_catalog["product"]
        wh1 = alpha_catalog["wh1"]

        # Buy 10 @ $10.00
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=p1,
            to_warehouse=wh1,
            quantity=Decimal("10"),
            unit_cost=Decimal("10.00"),
        )
        # Zero-cost promo PURCHASE_IN: 10 @ $0.00 -> WAC becomes $5.00
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=p1,
            to_warehouse=wh1,
            quantity=Decimal("10"),
            unit_cost=Decimal("0.00"),
        )
        lvl = StockLevel.objects.get(product=p1, warehouse=wh1)
        assert lvl.quantity == Decimal("20.0000")
        assert lvl.average_cost == Decimal("5.0000")

        # Negative ADJUSTMENT (shrinkage of 5 units from wh1)
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.ADJUSTMENT,
            product=p1,
            from_warehouse=wh1,
            quantity=Decimal("5"),
            note="Damaged units",
        )
        lvl.refresh_from_db()
        assert lvl.quantity == Decimal("15.0000")

        # Ambiguous ADJUSTMENT with both warehouses rejected
        with pytest.raises(ValidationError):
            record_stock_movement(
                tenant=tenant_a,
                user=alpha_users["manager"],
                movement_type=StockMovement.MovementType.ADJUSTMENT,
                product=p1,
                from_warehouse=wh1,
                to_warehouse=alpha_catalog["wh2"],
                quantity=Decimal("1"),
            )

        # RETURN of 5 @ $5.00 -> back to 20
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["staff"],
            movement_type=StockMovement.MovementType.RETURN,
            product=p1,
            to_warehouse=wh1,
            quantity=Decimal("5"),
            unit_cost=Decimal("5.00"),
        )
        lvl.refresh_from_db()
        assert lvl.quantity == Decimal("20.0000")
        assert AuditLog.objects.filter(tenant=tenant_a, action="STOCK_MOVEMENT_CREATED").count() == 4

    def test_inactive_product_and_validation_edge_cases(
        self, alpha_users, alpha_catalog, tenant_a
    ):
        alpha_catalog["product"].is_active = False
        alpha_catalog["product"].save()
        with pytest.raises(ValidationError):
            record_stock_movement(
                tenant=tenant_a,
                user=alpha_users["manager"],
                movement_type=StockMovement.MovementType.PURCHASE_IN,
                product=alpha_catalog["product"],
                to_warehouse=alpha_catalog["wh1"],
                quantity=Decimal("1"),
                unit_cost=Decimal("5.00"),
            )

    def test_movement_shape_validation_and_inactive_warehouse(
        self, make_auth_client, alpha_users, alpha_catalog
    ):
        client = make_auth_client(alpha_users["manager"])
        prod_id = str(alpha_catalog["product"].id)
        wh1_id = str(alpha_catalog["wh1"].id)
        wh2_id = str(alpha_catalog["wh2"].id)

        # Zero / negative quantity rejected
        assert (
            client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "PURCHASE_IN",
                    "product": prod_id,
                    "to_warehouse": wh1_id,
                    "quantity": "0",
                    "unit_cost": "10.00",
                },
                format="json",
            ).status_code
            == 400
        )

        # PURCHASE_IN with from_warehouse populated or missing unit_cost rejected
        assert (
            client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "PURCHASE_IN",
                    "product": prod_id,
                    "from_warehouse": wh2_id,
                    "to_warehouse": wh1_id,
                    "quantity": "5",
                    "unit_cost": "10.00",
                },
                format="json",
            ).status_code
            == 400
        )
        assert (
            client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "PURCHASE_IN",
                    "product": prod_id,
                    "to_warehouse": wh1_id,
                    "quantity": "5",
                },
                format="json",
            ).status_code
            == 400
        )

        # SALE_OUT with to_warehouse set rejected
        assert (
            client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "SALE_OUT",
                    "product": prod_id,
                    "from_warehouse": wh1_id,
                    "to_warehouse": wh2_id,
                    "quantity": "1",
                },
                format="json",
            ).status_code
            == 400
        )

        # Inactive warehouse rejected
        alpha_catalog["wh1"].is_active = False
        alpha_catalog["wh1"].save()
        assert (
            client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "PURCHASE_IN",
                    "product": prod_id,
                    "to_warehouse": wh1_id,
                    "quantity": "5",
                    "unit_cost": "10.00",
                },
                format="json",
            ).status_code
            == 400
        )

    def test_wac_reset_from_zero_transfer_blending_and_negative_to_zero_safe(
        self, alpha_users, alpha_catalog, tenant_a
    ):
        p = alpha_catalog["product"]
        wh1 = alpha_catalog["wh1"]
        wh2 = alpha_catalog["wh2"]
        mtype = StockMovement.MovementType

        # Buy 5 @ $10 into wh1, sell all 5 -> stock 0, then buy 10 @ $30 -> WAC resets cleanly to $30
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.PURCHASE_IN,
            product=p,
            to_warehouse=wh1,
            quantity=Decimal("5"),
            unit_cost=Decimal("10.00"),
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.SALE_OUT,
            product=p,
            from_warehouse=wh1,
            quantity=Decimal("5"),
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.PURCHASE_IN,
            product=p,
            to_warehouse=wh1,
            quantity=Decimal("10"),
            unit_cost=Decimal("30.00"),
        )
        lvl1 = StockLevel.objects.get(product=p, warehouse=wh1)
        assert lvl1.average_cost == Decimal("30.0000")

        # Buy 5 @ $10 into wh2, then transfer 5 from wh1 ($30) to wh2 -> wh2 has 10 @ $20.00
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.PURCHASE_IN,
            product=p,
            to_warehouse=wh2,
            quantity=Decimal("5"),
            unit_cost=Decimal("10.00"),
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.TRANSFER,
            product=p,
            from_warehouse=wh1,
            to_warehouse=wh2,
            quantity=Decimal("5"),
        )
        lvl2 = StockLevel.objects.get(product=p, warehouse=wh2)
        assert lvl2.quantity == Decimal("10.0000")
        assert lvl2.average_cost == Decimal("20.0000")

        # Negative to exact zero without ZeroDivisionError
        tenant_a.allow_negative_stock = True
        tenant_a.save()
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.SALE_OUT,
            product=p,
            from_warehouse=wh1,
            quantity=Decimal("10"),  # wh1 goes from 5 -> -5
        )
        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=mtype.PURCHASE_IN,
            product=p,
            to_warehouse=wh1,
            quantity=Decimal("5"),  # -5 + 5 = 0 exact
            unit_cost=Decimal("40.00"),
        )
        lvl1.refresh_from_db()
        assert lvl1.quantity == Decimal("0.0000")
        assert lvl1.total_value == Decimal("0.00")


@pytest.mark.django_db(transaction=True)
class TestConcurrencySafety:
    def test_concurrent_sale_out_cannot_oversell(self, tenant_a, alpha_users, alpha_catalog):
        # Skip SQLite in-memory multi-thread limitation if using :memory:, otherwise run concurrent threads
        from django.conf import settings

        if settings.DATABASES["default"]["NAME"] == ":memory:":
            pytest.skip("In-memory SQLite shares a single connection across threads; tested on file/Postgres DB.")

        record_stock_movement(
            tenant=tenant_a,
            user=alpha_users["manager"],
            movement_type=StockMovement.MovementType.PURCHASE_IN,
            product=alpha_catalog["product"],
            to_warehouse=alpha_catalog["wh1"],
            quantity=Decimal("10"),
            unit_cost=Decimal("10.00"),
        )

        def attempt_sale():
            connections.close_all()
            try:
                record_stock_movement(
                    tenant=tenant_a,
                    user=alpha_users["manager"],
                    movement_type=StockMovement.MovementType.SALE_OUT,
                    product=alpha_catalog["product"],
                    from_warehouse=alpha_catalog["wh1"],
                    quantity=Decimal("8"),
                )
                return "ok"
            except ValidationError:
                return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: attempt_sale(), range(2)))

        assert sorted(outcomes) == ["ok", "rejected"]
        lvl = StockLevel.objects.get(product=alpha_catalog["product"], warehouse=alpha_catalog["wh1"])
        assert lvl.quantity == Decimal("2.0000")
