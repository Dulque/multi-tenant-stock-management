from apps.core.permissions import IsSameTenantActiveUser


class TenantScopedViewSetMixin:
    """Enforce tenant filtering at the queryset level and tenant binding on creation."""

    permission_classes = (IsSameTenantActiveUser,)

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        user = self.request.user
        if not user or not user.is_authenticated or not getattr(user, "tenant_id", None):
            return queryset.none()
        return queryset.filter(tenant_id=user.tenant_id)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.user.tenant)
