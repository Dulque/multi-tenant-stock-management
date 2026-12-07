from rest_framework import serializers


class TenantScopedPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """Restrict related object selection strictly to the authenticated user's tenant."""

    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.context.get("request")
        if queryset is None or request is None:
            return queryset
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated or not getattr(user, "tenant_id", None):
            return queryset.none()
        return queryset.filter(tenant_id=user.tenant_id)
