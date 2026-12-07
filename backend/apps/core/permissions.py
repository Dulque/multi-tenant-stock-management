from rest_framework.permissions import SAFE_METHODS, BasePermission

STAFF_ALLOWED_MOVEMENT_TYPES = {"PURCHASE_IN", "SALE_OUT", "RETURN"}


class IsSameTenantActiveUser(BasePermission):
    """Ensure the caller is active, belongs to an active tenant, and owns accessed objects."""

    message = "Active tenant membership is required."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        if not getattr(user, "tenant_id", None):
            return False
        if not user.tenant.is_active:
            return False
        return True

    def has_object_permission(self, request, view, obj):
        if not self.has_permission(request, view):
            return False
        if hasattr(obj, "tenant_id"):
            return obj.tenant_id == request.user.tenant_id
        return obj.id == request.user.tenant_id


class IsTenantAdmin(IsSameTenantActiveUser):
    message = "Admin role is required for this action."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == "ADMIN"


class IsTenantManagerOrAdmin(IsSameTenantActiveUser):
    message = "Manager or Admin role is required for this action."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role in ("ADMIN", "MANAGER")


class CatalogPermission(IsSameTenantActiveUser):
    """All tenant users can read catalog items; only Manager/Admin can mutate."""

    message = "Manager or Admin role is required to modify catalog resources."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in ("ADMIN", "MANAGER")


class StockMovementPermission(IsSameTenantActiveUser):
    """
    All roles can read movements.
    Admin/Manager can create any movement type.
    Staff can record stock in/out only (PURCHASE_IN, SALE_OUT, RETURN), not TRANSFER or ADJUSTMENT.
    """

    message = "You do not have permission to record this type of stock movement."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in SAFE_METHODS:
            return True
        if request.user.role in ("ADMIN", "MANAGER"):
            return True
        if request.user.role == "STAFF" and request.method == "POST":
            movement_type = request.data.get("movement_type")
            if movement_type in ("TRANSFER", "ADJUSTMENT"):
                return False
            return True
        return False
