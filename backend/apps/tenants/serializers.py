from rest_framework import serializers

from apps.tenants.models import Tenant


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ("id", "name", "slug", "allow_negative_stock", "is_active", "created_at")
        read_only_fields = ("id", "slug", "is_active", "created_at")
