from io import StringIO

import pytest
from django.core.management import call_command

from apps.audit.models import AuditLog
from apps.catalog.models import Product
from apps.tenants.models import Tenant


@pytest.mark.django_db
class TestAPIStandardsAndAudit:
    def test_pagination_cap_invalid_uuid_and_unified_error_envelope(
        self, make_auth_client, alpha_users, tenant_a
    ):
        for i in range(5):
            Product.objects.create(
                tenant=tenant_a,
                sku=f"PAG-{i}",
                name=f"Product {i}",
                cost_price="1.00",
                selling_price="2.00",
            )
        client = make_auth_client(alpha_users["admin"])

        # Pagination works & invalid UUID gives clean JSON error envelope
        res = client.get("/api/v1/products/?page_size=2")
        assert res.status_code == 200
        assert len(res.json()["results"]) == 2

        # Huge page_size is capped cleanly (not 500 or unbounded) and invalid ordering does not 500
        big_page = client.get("/api/v1/products/?page_size=1000000&ordering=nonexistent_field")
        assert big_page.status_code == 200
        assert len(big_page.json()["results"]) <= 100

        bad_uuid = client.get("/api/v1/products/not-a-uuid/")
        assert bad_uuid.status_code == 404
        assert "error" in bad_uuid.json()
        assert bad_uuid.json()["error"]["code"] == "not_found"

    def test_products_csv_export_is_tenant_scoped(
        self, make_auth_client, alpha_users, alpha_catalog, beta_catalog
    ):
        client = make_auth_client(alpha_users["admin"])
        resp = client.get("/api/v1/products/export-csv/")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "text/csv"
        body = resp.content.decode("utf-8")
        assert "Alpha Widget" in body
        assert "Beta Secret Widget" not in body

    def test_openapi_schema_and_docs_available(self, api_client):
        schema = api_client.get("/api/schema/")
        assert schema.status_code == 200
        docs = api_client.get("/api/docs/")
        assert docs.status_code == 200

    def test_audit_log_records_user_role_changes_and_is_immutable(
        self, make_auth_client, alpha_users
    ):
        client = make_auth_client(alpha_users["admin"])
        client.patch(
            f"/api/v1/users/{alpha_users['staff'].id}/",
            {"role": "MANAGER"},
            format="json",
        )
        logs = client.get("/api/v1/audit-logs/?action=USER_ROLE_CHANGED").json()
        assert logs["count"] == 1
        assert logs["results"][0]["metadata"]["from_role"] == "STAFF"
        assert logs["results"][0]["metadata"]["to_role"] == "MANAGER"

        log_id = logs["results"][0]["id"]
        assert client.patch(f"/api/v1/audit-logs/{log_id}/", {}, format="json").status_code == 405
        assert client.delete(f"/api/v1/audit-logs/{log_id}/").status_code == 405

        log_obj = AuditLog.objects.get(pk=log_id)
        with pytest.raises(ValueError):
            log_obj.delete()

    def test_seed_demo_command_is_idempotent(self):
        out = StringIO()
        call_command("seed_demo", stdout=out)
        assert Tenant.objects.filter(slug="acme-distribution").exists()
        # Running a second time safely skips
        call_command("seed_demo", stdout=out)
        assert Tenant.objects.filter(slug="acme-distribution").count() == 1
