from decimal import Decimal

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User
from apps.catalog.models import Product, Supplier, Warehouse
from apps.tenants.models import Tenant


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_auth_client():
    def _make(user: User) -> APIClient:
        client = APIClient()
        refresh = RefreshToken.for_user(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {str(refresh.access_token)}")
        return client

    return _make


@pytest.fixture
def tenant_a(db):
    return Tenant.objects.create(name="Alpha Corp", slug="alpha-corp", allow_negative_stock=False)


@pytest.fixture
def tenant_b(db):
    return Tenant.objects.create(name="Beta LLC", slug="beta-llc", allow_negative_stock=False)


@pytest.fixture
def alpha_users(tenant_a):
    admin = User.objects.create_user(
        email="admin@alpha.test",
        password="StrongPassword123!",
        full_name="Alpha Admin",
        tenant=tenant_a,
        role=User.Role.ADMIN,
    )
    manager = User.objects.create_user(
        email="manager@alpha.test",
        password="StrongPassword123!",
        full_name="Alpha Manager",
        tenant=tenant_a,
        role=User.Role.MANAGER,
    )
    staff = User.objects.create_user(
        email="staff@alpha.test",
        password="StrongPassword123!",
        full_name="Alpha Staff",
        tenant=tenant_a,
        role=User.Role.STAFF,
    )
    return {"admin": admin, "manager": manager, "staff": staff}


@pytest.fixture
def beta_users(tenant_b):
    admin = User.objects.create_user(
        email="admin@beta.test",
        password="StrongPassword123!",
        full_name="Beta Admin",
        tenant=tenant_b,
        role=User.Role.ADMIN,
    )
    manager = User.objects.create_user(
        email="manager@beta.test",
        password="StrongPassword123!",
        full_name="Beta Manager",
        tenant=tenant_b,
        role=User.Role.MANAGER,
    )
    return {"admin": admin, "manager": manager}


@pytest.fixture
def alpha_catalog(tenant_a):
    wh1 = Warehouse.objects.create(tenant=tenant_a, name="Alpha East", code="WH-E")
    wh2 = Warehouse.objects.create(tenant=tenant_a, name="Alpha West", code="WH-W")
    supplier = Supplier.objects.create(tenant=tenant_a, name="Alpha Supplier")
    product = Product.objects.create(
        tenant=tenant_a,
        sku="SKU-100",
        name="Alpha Widget",
        category="Hardware",
        unit_of_measure="pcs",
        cost_price=Decimal("10.00"),
        selling_price=Decimal("20.00"),
        reorder_level=Decimal("5.0000"),
    )
    return {"wh1": wh1, "wh2": wh2, "supplier": supplier, "product": product}


@pytest.fixture
def beta_catalog(tenant_b):
    wh1 = Warehouse.objects.create(tenant=tenant_b, name="Beta Central", code="WH-B1")
    supplier = Supplier.objects.create(tenant=tenant_b, name="Beta Supplier")
    product = Product.objects.create(
        tenant=tenant_b,
        sku="SKU-100",
        name="Beta Secret Widget",
        category="Hardware",
        unit_of_measure="pcs",
        cost_price=Decimal("50.00"),
        selling_price=Decimal("99.00"),
        reorder_level=Decimal("3.0000"),
    )
    return {"wh1": wh1, "supplier": supplier, "product": product}
