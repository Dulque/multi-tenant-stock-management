from decimal import Decimal

from rest_framework import serializers

from apps.catalog.models import Product, Supplier, Warehouse


class ProductSerializer(serializers.ModelSerializer):
    total_stock = serializers.DecimalField(
        max_digits=14,
        decimal_places=4,
        read_only=True,
        default=Decimal("0.0000"),
    )
    is_low_stock = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Product
        fields = (
            "id",
            "sku",
            "name",
            "category",
            "unit_of_measure",
            "cost_price",
            "selling_price",
            "reorder_level",
            "barcode",
            "is_active",
            "total_stock",
            "is_low_stock",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "total_stock", "is_low_stock", "created_at", "updated_at")

    def validate_sku(self, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise serializers.ValidationError("SKU cannot be blank.")
        request = self.context.get("request")
        if request and getattr(request.user, "tenant_id", None):
            qs = Product.objects.filter(tenant_id=request.user.tenant_id, sku=normalized)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("A product with this SKU already exists in your company.")
        return normalized


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ("id", "name", "code", "location", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_code(self, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise serializers.ValidationError("Warehouse code cannot be blank.")
        request = self.context.get("request")
        if request and getattr(request.user, "tenant_id", None):
            qs = Warehouse.objects.filter(tenant_id=request.user.tenant_id, code=normalized)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "A warehouse with this code already exists in your company."
                )
        return normalized


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = (
            "id",
            "name",
            "contact_name",
            "email",
            "phone",
            "address",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
