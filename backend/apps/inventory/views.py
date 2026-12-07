from decimal import Decimal

import django_filters
from django.db.models import DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.utils.dateparse import parse_date, parse_datetime
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import mixins, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product, Warehouse
from apps.core.mixins import TenantScopedViewSetMixin
from apps.core.permissions import IsSameTenantActiveUser, IsTenantManagerOrAdmin, StockMovementPermission
from apps.inventory.models import StockLevel, StockMovement
from apps.inventory.serializers import StockMovementSerializer


class StockMovementFilter(django_filters.FilterSet):
    movement_type = django_filters.ChoiceFilter(choices=StockMovement.MovementType.choices)
    start_date = django_filters.DateTimeFilter(field_name="timestamp", lookup_expr="gte")
    end_date = django_filters.DateTimeFilter(field_name="timestamp", lookup_expr="lte")
    warehouse = django_filters.UUIDFilter(method="filter_warehouse")

    class Meta:
        model = StockMovement
        fields = ("movement_type", "product", "from_warehouse", "to_warehouse", "supplier")

    def filter_warehouse(self, queryset, name, value):
        return queryset.filter(Q(from_warehouse_id=value) | Q(to_warehouse_id=value))


class StockMovementViewSet(
    TenantScopedViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = StockMovement.objects.select_related(
        "product",
        "from_warehouse",
        "to_warehouse",
        "supplier",
        "created_by",
    ).all()
    serializer_class = StockMovementSerializer
    permission_classes = (StockMovementPermission,)
    filterset_class = StockMovementFilter
    search_fields = ("reference_number", "note", "product__sku", "product__name")
    ordering_fields = ("timestamp", "created_at", "quantity", "movement_type")
    ordering = ("-timestamp", "-created_at")
    http_method_names = ["get", "post", "head", "options"]


def _parse_date_bounds(request):
    start_raw = request.query_params.get("start_date")
    end_raw = request.query_params.get("end_date")
    start_dt = None
    end_dt = None

    if start_raw:
        start_dt = parse_datetime(start_raw) or parse_date(start_raw)
        if start_dt is None:
            raise ValidationError({"start_date": "Invalid start_date format. Use ISO date or datetime."})
    if end_raw:
        end_dt = parse_datetime(end_raw) or parse_date(end_raw)
        if end_dt is None:
            raise ValidationError({"end_date": "Invalid end_date format. Use ISO date or datetime."})

    if start_dt and end_dt:
        start_cmp = start_dt.date() if hasattr(start_dt, "date") else start_dt
        end_cmp = end_dt.date() if hasattr(end_dt, "date") else end_dt
        if start_cmp > end_cmp:
            raise ValidationError({"date_range": "start_date cannot be after end_date."})
    return start_raw, end_raw


class DashboardSummaryView(APIView):
    permission_classes = (IsSameTenantActiveUser,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        tenant_id = request.user.tenant_id
        active_products = Product.objects.filter(tenant_id=tenant_id, is_active=True).annotate(
            total_stock=Coalesce(
                Sum("stock_levels__quantity"),
                Value(Decimal("0.0000")),
                output_field=DecimalField(max_digits=14, decimal_places=4),
            )
        )
        total_skus = active_products.count()
        low_stock_count = active_products.filter(total_stock__lte=F("reorder_level")).count()
        warehouse_count = Warehouse.objects.filter(tenant_id=tenant_id, is_active=True).count()

        levels = StockLevel.objects.filter(tenant_id=tenant_id, product__is_active=True)
        total_value = sum(
            (lvl.quantity * lvl.average_cost for lvl in levels if lvl.quantity > Decimal("0")),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))

        recent_movements = StockMovement.objects.filter(tenant_id=tenant_id).select_related(
            "product", "from_warehouse", "to_warehouse", "supplier", "created_by"
        )[:10]

        return Response(
            {
                "total_skus": total_skus,
                "warehouse_count": warehouse_count,
                "low_stock_count": low_stock_count,
                "total_stock_value": f"{total_value:.2f}" if request.user.role in ("ADMIN", "MANAGER") else None,
                "recent_movements": StockMovementSerializer(recent_movements, many=True).data,
            }
        )


class StockSummaryPerWarehouseReportView(APIView):
    permission_classes = (IsTenantManagerOrAdmin,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        tenant_id = request.user.tenant_id
        warehouses = Warehouse.objects.filter(tenant_id=tenant_id).order_by("name")
        warehouse_id = request.query_params.get("warehouse")
        if warehouse_id:
            warehouses = warehouses.filter(id=warehouse_id)

        levels = StockLevel.objects.filter(tenant_id=tenant_id, warehouse__in=warehouses).select_related(
            "product", "warehouse"
        )
        levels_by_wh = {}
        for lvl in levels:
            levels_by_wh.setdefault(lvl.warehouse_id, []).append(lvl)

        results = []
        for wh in warehouses:
            wh_levels = levels_by_wh.get(wh.id, [])
            total_units = sum((l.quantity for l in wh_levels), Decimal("0.0000"))
            total_val = sum(
                (l.quantity * l.average_cost for l in wh_levels if l.quantity > Decimal("0")),
                Decimal("0.00"),
            ).quantize(Decimal("0.01"))
            items = [
                {
                    "product_id": str(l.product_id),
                    "sku": l.product.sku,
                    "product_name": l.product.name,
                    "quantity": f"{l.quantity:.4f}",
                    "average_cost": f"{l.average_cost:.4f}",
                    "value": f"{max(l.quantity, Decimal('0')) * l.average_cost:.2f}",
                }
                for l in wh_levels
            ]
            results.append(
                {
                    "warehouse_id": str(wh.id),
                    "warehouse_code": wh.code,
                    "warehouse_name": wh.name,
                    "is_active": wh.is_active,
                    "sku_count": sum(1 for l in wh_levels if l.quantity != Decimal("0")),
                    "total_units": f"{total_units:.4f}",
                    "total_value": f"{total_val:.2f}",
                    "items": items,
                }
            )
        return Response({"results": results})


class LowStockReportView(APIView):
    permission_classes = (IsTenantManagerOrAdmin,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        tenant_id = request.user.tenant_id
        low_products = (
            Product.objects.filter(tenant_id=tenant_id, is_active=True)
            .annotate(
                total_stock=Coalesce(
                    Sum("stock_levels__quantity"),
                    Value(Decimal("0.0000")),
                    output_field=DecimalField(max_digits=14, decimal_places=4),
                )
            )
            .filter(total_stock__lte=F("reorder_level"))
            .order_by("total_stock", "name")
        )
        results = [
            {
                "product_id": str(p.id),
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "unit_of_measure": p.unit_of_measure,
                "total_stock": f"{p.total_stock:.4f}",
                "reorder_level": f"{p.reorder_level:.4f}",
                "deficit": f"{max(p.reorder_level - p.total_stock, Decimal('0.0000')):.4f}",
            }
            for p in low_products
        ]
        return Response({"count": len(results), "results": results})


class MovementHistoryReportView(APIView):
    permission_classes = (IsTenantManagerOrAdmin,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        tenant_id = request.user.tenant_id
        start_raw, end_raw = _parse_date_bounds(request)

        qs = (
            StockMovement.objects.filter(tenant_id=tenant_id)
            .select_related("product", "from_warehouse", "to_warehouse", "supplier", "created_by")
            .order_by("-timestamp", "-created_at")
        )
        movement_type = request.query_params.get("movement_type")
        if movement_type:
            qs = qs.filter(movement_type=movement_type)
        product_id = request.query_params.get("product")
        if product_id:
            qs = qs.filter(product_id=product_id)
        warehouse_id = request.query_params.get("warehouse")
        if warehouse_id:
            qs = qs.filter(Q(from_warehouse_id=warehouse_id) | Q(to_warehouse_id=warehouse_id))

        if start_raw:
            start_dt = parse_datetime(start_raw)
            if start_dt:
                qs = qs.filter(timestamp__gte=start_dt)
            else:
                qs = qs.filter(timestamp__date__gte=parse_date(start_raw))
        if end_raw:
            end_dt = parse_datetime(end_raw)
            if end_dt:
                qs = qs.filter(timestamp__lte=end_dt)
            else:
                qs = qs.filter(timestamp__date__lte=parse_date(end_raw))

        total_quantity = qs.aggregate(
            total=Coalesce(
                Sum("quantity"),
                Value(Decimal("0.0000")),
                output_field=DecimalField(max_digits=14, decimal_places=4),
            )
        )["total"]

        return Response(
            {
                "count": qs.count(),
                "total_quantity": f"{total_quantity:.4f}",
                "results": StockMovementSerializer(qs[:200], many=True).data,
            }
        )


class InventoryValuationReportView(APIView):
    permission_classes = (IsTenantManagerOrAdmin,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        tenant_id = request.user.tenant_id
        levels = (
            StockLevel.objects.filter(tenant_id=tenant_id, product__is_active=True)
            .select_related("product", "warehouse")
            .order_by("product__name", "warehouse__name")
        )

        by_product = {}
        grand_total_value = Decimal("0.00")

        for lvl in levels:
            val = (
                (lvl.quantity * lvl.average_cost).quantize(Decimal("0.01"))
                if lvl.quantity > Decimal("0")
                else Decimal("0.00")
            )
            grand_total_value += val
            entry = by_product.setdefault(
                lvl.product_id,
                {
                    "product_id": str(lvl.product_id),
                    "sku": lvl.product.sku,
                    "name": lvl.product.name,
                    "category": lvl.product.category,
                    "total_quantity": Decimal("0.0000"),
                    "total_value": Decimal("0.00"),
                    "warehouses": [],
                },
            )
            entry["total_quantity"] += lvl.quantity
            entry["total_value"] += val
            entry["warehouses"].append(
                {
                    "warehouse_id": str(lvl.warehouse_id),
                    "warehouse_code": lvl.warehouse.code,
                    "warehouse_name": lvl.warehouse.name,
                    "quantity": f"{lvl.quantity:.4f}",
                    "average_cost": f"{lvl.average_cost:.4f}",
                    "total_value": f"{val:.2f}",
                }
            )

        items = []
        for entry in by_product.values():
            qty = entry["total_quantity"]
            val = entry["total_value"].quantize(Decimal("0.01"))
            blended_wac = (
                (val / qty).quantize(Decimal("0.0001")) if qty > Decimal("0") else Decimal("0.0000")
            )
            items.append(
                {
                    "product_id": entry["product_id"],
                    "sku": entry["sku"],
                    "name": entry["name"],
                    "category": entry["category"],
                    "total_quantity": f"{qty:.4f}",
                    "weighted_average_cost": f"{blended_wac:.4f}",
                    "total_value": f"{val:.2f}",
                    "warehouses": entry["warehouses"],
                }
            )

        return Response(
            {
                "total_inventory_value": f"{grand_total_value.quantize(Decimal('0.01')):.2f}",
                "product_count": len(items),
                "results": items,
            }
        )
