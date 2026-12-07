import csv
from decimal import Decimal

import django_filters
from django.db.models import BooleanField, Case, DecimalField, F, Sum, Value, When
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.catalog.models import Product, Supplier, Warehouse
from apps.catalog.serializers import ProductSerializer, SupplierSerializer, WarehouseSerializer
from apps.core.mixins import TenantScopedViewSetMixin
from apps.core.permissions import CatalogPermission
from apps.inventory.models import StockLevel
from apps.inventory.serializers import WarehouseStockItemSerializer


class ProductFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(lookup_expr="iexact")
    is_active = django_filters.BooleanFilter()
    is_low_stock = django_filters.BooleanFilter(field_name="is_low_stock")

    class Meta:
        model = Product
        fields = ("category", "is_active", "is_low_stock")


class ProductViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = (CatalogPermission,)
    filterset_class = ProductFilter
    search_fields = ("sku", "name", "category", "barcode")
    ordering_fields = ("name", "sku", "cost_price", "selling_price", "total_stock", "created_at")
    ordering = ("name",)

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.annotate(
            total_stock=Coalesce(
                Sum("stock_levels__quantity"),
                Value(Decimal("0.0000")),
                output_field=DecimalField(max_digits=14, decimal_places=4),
            )
        ).annotate(
            is_low_stock=Case(
                When(total_stock__lte=F("reorder_level"), then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    @action(detail=False, methods=["get"], url_path="export-csv")
    def export_csv(self, request):
        qs = self.filter_queryset(self.get_queryset())
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="products_stock.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "SKU",
                "Name",
                "Category",
                "Unit",
                "Cost Price",
                "Selling Price",
                "Total Stock",
                "Reorder Level",
                "Low Stock",
                "Barcode",
                "Active",
            ]
        )
        for p in qs:
            writer.writerow(
                [
                    p.sku,
                    p.name,
                    p.category,
                    p.unit_of_measure,
                    f"{p.cost_price:.2f}",
                    f"{p.selling_price:.2f}",
                    f"{p.total_stock:.4f}",
                    f"{p.reorder_level:.4f}",
                    "Yes" if p.is_low_stock else "No",
                    p.barcode,
                    "Yes" if p.is_active else "No",
                ]
            )
        return response


class WarehouseFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Warehouse
        fields = ("is_active",)


class WarehouseViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Warehouse.objects.all()
    serializer_class = WarehouseSerializer
    permission_classes = (CatalogPermission,)
    filterset_class = WarehouseFilter
    search_fields = ("name", "code", "location")
    ordering_fields = ("name", "code", "created_at")
    ordering = ("name",)

    @action(detail=True, methods=["get"], url_path="stock")
    def stock(self, request, pk=None):
        warehouse = self.get_object()
        levels = (
            StockLevel.objects.filter(tenant_id=request.user.tenant_id, warehouse=warehouse)
            .select_related("product")
            .order_by("product__name")
        )
        page = self.paginate_queryset(levels)
        if page is not None:
            return self.get_paginated_response(WarehouseStockItemSerializer(page, many=True).data)
        return Response(WarehouseStockItemSerializer(levels, many=True).data)


class SupplierFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter()

    class Meta:
        model = Supplier
        fields = ("is_active",)


class SupplierViewSet(TenantScopedViewSetMixin, viewsets.ModelViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    permission_classes = (CatalogPermission,)
    filterset_class = SupplierFilter
    search_fields = ("name", "contact_name", "email", "phone")
    ordering_fields = ("name", "created_at")
    ordering = ("name",)
