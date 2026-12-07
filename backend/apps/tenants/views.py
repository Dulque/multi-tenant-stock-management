from rest_framework import generics
from rest_framework.permissions import SAFE_METHODS

from apps.audit.services import record_audit_log
from apps.core.permissions import IsSameTenantActiveUser, IsTenantAdmin
from apps.tenants.serializers import TenantSerializer


class TenantSettingsView(generics.RetrieveUpdateAPIView):
    serializer_class = TenantSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsSameTenantActiveUser()]
        return [IsTenantAdmin()]

    def get_object(self):
        return self.request.user.tenant

    def perform_update(self, serializer):
        tenant = self.get_object()
        old_allow_neg = tenant.allow_negative_stock
        old_name = tenant.name
        updated = serializer.save()
        record_audit_log(
            tenant=updated,
            actor=self.request.user,
            action="TENANT_SETTINGS_UPDATED",
            target_type="Tenant",
            target_id=updated.id,
            metadata={
                "before": {"name": old_name, "allow_negative_stock": old_allow_neg},
                "after": {
                    "name": updated.name,
                    "allow_negative_stock": updated.allow_negative_stock,
                },
            },
        )
