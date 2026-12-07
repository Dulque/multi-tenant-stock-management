from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import InviteToken, User
from apps.tenants.models import Tenant


@pytest.mark.django_db
class TestAuthAndRBAC:
    def test_company_signup_creates_tenant_and_admin_atomically(self, api_client):
        resp = api_client.post(
            "/api/v1/auth/signup/",
            {
                "company_name": "Gamma Logistics",
                "full_name": "Grace Founder",
                "email": "Grace@Gamma.io",
                "password": "ComplexPassword!99",
            },
            format="json",
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["user"]["email"] == "grace@gamma.io"
        assert data["user"]["role"] == "ADMIN"
        assert data["tenant"]["name"] == "Gamma Logistics"
        assert "access" in data and "refresh" in data

        # Case-insensitive duplicate email fails
        dup = api_client.post(
            "/api/v1/auth/signup/",
            {
                "company_name": "Other Co",
                "full_name": "Other",
                "email": "grace@gamma.io",
                "password": "ComplexPassword!99",
            },
            format="json",
        )
        assert dup.status_code == 400

        # Weak password fails without creating orphan tenant
        before_tenants = Tenant.objects.count()
        weak = api_client.post(
            "/api/v1/auth/signup/",
            {
                "company_name": "Orphan Co",
                "full_name": "Weak",
                "email": "weak@orphan.io",
                "password": "123",
            },
            format="json",
        )
        assert weak.status_code == 400
        assert Tenant.objects.count() == before_tenants

    def test_refresh_rotation_blacklists_reused_token_and_logout(self, api_client, alpha_users):
        login = api_client.post(
            "/api/v1/auth/login/",
            {"email": "admin@alpha.test", "password": "StrongPassword123!"},
            format="json",
        ).json()
        old_refresh = login["refresh"]

        rotated = api_client.post("/api/v1/auth/token/refresh/", {"refresh": old_refresh}, format="json")
        assert rotated.status_code == 200
        new_refresh = rotated.json()["refresh"]

        # Replay of rotated token must fail
        replay = api_client.post("/api/v1/auth/token/refresh/", {"refresh": old_refresh}, format="json")
        assert replay.status_code == 401

        # Logout blacklists new_refresh
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated.json()['access']}")
        logout = api_client.post("/api/v1/auth/logout/", {"refresh": new_refresh}, format="json")
        assert logout.status_code == 200
        after_logout = api_client.post("/api/v1/auth/token/refresh/", {"refresh": new_refresh}, format="json")
        assert after_logout.status_code == 401

    def test_deactivated_user_and_deactivated_tenant_rejected_immediately(
        self, make_auth_client, alpha_users, tenant_a
    ):
        staff_client = make_auth_client(alpha_users["staff"])
        assert staff_client.get("/api/v1/products/").status_code == 200

        alpha_users["staff"].is_active = False
        alpha_users["staff"].save()
        assert staff_client.get("/api/v1/products/").status_code == 401

        admin_client = make_auth_client(alpha_users["admin"])
        tenant_a.is_active = False
        tenant_a.save()
        assert admin_client.get("/api/v1/products/").status_code == 401

    def test_invite_flow_single_use_expiry_and_cross_tenant_hijack_prevention(
        self, api_client, make_auth_client, alpha_users, beta_users
    ):
        admin_client = make_auth_client(alpha_users["admin"])
        inv_resp = admin_client.post(
            "/api/v1/users/invite/",
            {"email": "newstaff@alpha.test", "role": "STAFF"},
            format="json",
        )
        assert inv_resp.status_code == 201
        token = inv_resp.json()["token"]

        accept = api_client.post(
            "/api/v1/auth/invites/accept/",
            {"token": token, "full_name": "New Staff", "password": "StrongPassword123!"},
            format="json",
        )
        assert accept.status_code == 201
        assert accept.json()["user"]["role"] == "STAFF"
        assert accept.json()["tenant"]["id"] == str(alpha_users["admin"].tenant_id)

        # Single-use: second accept fails
        reuse = api_client.post(
            "/api/v1/auth/invites/accept/",
            {"token": token, "full_name": "Hacker", "password": "StrongPassword123!"},
            format="json",
        )
        assert reuse.status_code == 400

        # Expired token fails
        expired = InviteToken.objects.create(
            tenant=alpha_users["admin"].tenant,
            email="expired@alpha.test",
            role=User.Role.MANAGER,
            expires_at=timezone.now() - timedelta(hours=1),
        )
        exp_resp = api_client.post(
            "/api/v1/auth/invites/accept/",
            {"token": expired.token, "full_name": "Late", "password": "StrongPassword123!"},
            format="json",
        )
        assert exp_resp.status_code == 400

        # Existing user in Beta cannot be invited
        hijack = admin_client.post(
            "/api/v1/users/invite/",
            {"email": beta_users["admin"].email, "role": "STAFF"},
            format="json",
        )
        assert hijack.status_code == 400

    def test_role_permissions_matrix_and_live_demotion(
        self, make_auth_client, alpha_users, alpha_catalog
    ):
        staff_client = make_auth_client(alpha_users["staff"])
        manager_client = make_auth_client(alpha_users["manager"])
        admin_client = make_auth_client(alpha_users["admin"])

        # Staff: can read products, cannot mutate catalog, cannot view reports/users/audit, cannot TRANSFER/ADJUSTMENT
        assert staff_client.get("/api/v1/products/").status_code == 200
        assert (
            staff_client.post(
                "/api/v1/products/",
                {"sku": "NEW-1", "name": "Blocked", "cost_price": "1", "selling_price": "2"},
                format="json",
            ).status_code
            == 403
        )
        assert (
            staff_client.post(
                "/api/v1/warehouses/",
                {"name": "WH-X", "code": "WH-X"},
                format="json",
            ).status_code
            == 403
        )
        assert staff_client.get("/api/v1/reports/valuation/").status_code == 403
        assert staff_client.get("/api/v1/reports/low-stock/").status_code == 403
        assert staff_client.get("/api/v1/users/").status_code == 403
        assert staff_client.get("/api/v1/audit-logs/").status_code == 403
        assert (
            staff_client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "TRANSFER",
                    "product": str(alpha_catalog["product"].id),
                    "from_warehouse": str(alpha_catalog["wh1"].id),
                    "to_warehouse": str(alpha_catalog["wh2"].id),
                    "quantity": "1",
                },
                format="json",
            ).status_code
            == 403
        )
        # Staff CAN record PURCHASE_IN
        assert (
            staff_client.post(
                "/api/v1/stock-movements/",
                {
                    "movement_type": "PURCHASE_IN",
                    "product": str(alpha_catalog["product"].id),
                    "to_warehouse": str(alpha_catalog["wh1"].id),
                    "quantity": "5",
                    "unit_cost": "10.00",
                },
                format="json",
            ).status_code
            == 201
        )

        # Self role escalation ignored
        staff_client.patch("/api/v1/auth/me/", {"role": "ADMIN", "full_name": "Staff Updated"}, format="json")
        alpha_users["staff"].refresh_from_db()
        assert alpha_users["staff"].role == User.Role.STAFF
        assert alpha_users["staff"].full_name == "Staff Updated"

        # Manager: can create products & view reports, cannot manage users or tenant settings
        assert (
            manager_client.post(
                "/api/v1/products/",
                {"sku": "MGR-1", "name": "Manager Product", "cost_price": "5", "selling_price": "9"},
                format="json",
            ).status_code
            == 201
        )
        assert manager_client.get("/api/v1/reports/valuation/").status_code == 200
        assert manager_client.post("/api/v1/users/invite/", {"email": "x@y.com"}, format="json").status_code == 403
        assert (
            manager_client.patch(
                "/api/v1/tenant/settings/",
                {"allow_negative_stock": True},
                format="json",
            ).status_code
            == 403
        )

        # Admin: cannot demote or deactivate the last active Admin
        assert (
            admin_client.patch(
                f"/api/v1/users/{alpha_users['admin'].id}/",
                {"role": "STAFF"},
                format="json",
            ).status_code
            == 400
        )
        assert (
            admin_client.patch(
                f"/api/v1/users/{alpha_users['admin'].id}/",
                {"is_active": False},
                format="json",
            ).status_code
            == 400
        )

        # Live demotion of Manager -> Staff takes effect immediately with existing JWT
        demote = admin_client.patch(
            f"/api/v1/users/{alpha_users['manager'].id}/",
            {"role": "STAFF"},
            format="json",
        )
        assert demote.status_code == 200
        assert (
            manager_client.post(
                "/api/v1/products/",
                {"sku": "MGR-2", "name": "Blocked Now", "cost_price": "5", "selling_price": "9"},
                format="json",
            ).status_code
            == 403
        )

    def test_auth_rate_limiting_triggers_429(self, api_client, monkeypatch):
        from django.core.cache import cache
        from rest_framework.throttling import ScopedRateThrottle

        cache.clear()
        monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "2/minute"})
        r1 = api_client.post("/api/v1/auth/login/", {"email": "a@b.c", "password": "x"}, format="json")
        r2 = api_client.post("/api/v1/auth/login/", {"email": "a@b.c", "password": "x"}, format="json")
        r3 = api_client.post("/api/v1/auth/login/", {"email": "a@b.c", "password": "x"}, format="json")
        assert r1.status_code == 400
        assert r2.status_code == 400
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "rate_limit_exceeded"

    def test_tampered_jwt_forged_claims_and_access_as_refresh_rejected(
        self, api_client, alpha_users
    ):
        refresh = RefreshToken.for_user(alpha_users["staff"])
        access_str = str(refresh.access_token)

        # Tampered JWT signature
        header, payload, sig = access_str.split(".")
        tampered = f"{header}.{payload}.invalidsignature"
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tampered}")
        assert api_client.get("/api/v1/products/").status_code == 401

        # Access token passed as refresh token
        api_client.credentials()
        resp = api_client.post(
            "/api/v1/auth/token/refresh/",
            {"refresh": access_str},
            format="json",
        )
        assert resp.status_code == 401

    def test_invalid_invite_token_and_manager_cannot_deactivate_admin(
        self, api_client, make_auth_client, alpha_users
    ):
        # Random unknown invite token
        bad_inv = api_client.post(
            "/api/v1/auth/invites/accept/",
            {"token": "non-existent-random-token", "full_name": "X", "password": "StrongPassword123!"},
            format="json",
        )
        assert bad_inv.status_code == 400

        # Manager cannot deactivate Admin or inject invite role
        mgr_client = make_auth_client(alpha_users["manager"])
        assert (
            mgr_client.patch(
                f"/api/v1/users/{alpha_users['admin'].id}/",
                {"is_active": False},
                format="json",
            ).status_code
            == 403
        )
        assert (
            mgr_client.post(
                "/api/v1/users/invite/",
                {"email": "hacker@alpha.test", "role": "ADMIN"},
                format="json",
            ).status_code
            == 403
        )
