import django_filters
from rest_framework import viewsets

from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.core.mixins import TenantScopedViewSetMixin
from apps.core.permissions import IsTenantManagerOrAdmin


class AuditLogFilter(django_filters.FilterSet):
    action = django_filters.CharFilter(lookup_expr="iexact")
    target_type = django_filters.CharFilter(lookup_expr="iexact")
    start_date = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="gte")
    end_date = django_filters.DateTimeFilter(field_name="created_at", lookup_expr="lte")

    class Meta:
        model = AuditLog
        fields = ("action", "target_type", "actor")


class AuditLogViewSet(TenantScopedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor").all()
    serializer_class = AuditLogSerializer
    permission_classes = (IsTenantManagerOrAdmin,)
    filterset_class = AuditLogFilter
    search_fields = ("action", "actor_email", "target_type", "target_id")
    ordering_fields = ("created_at", "action")
    ordering = ("-created_at",)
