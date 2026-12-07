from rest_framework import serializers

from apps.catalog.models import Product, Supplier, Warehouse
from apps.core.serializers import TenantScopedPrimaryKeyRelatedField
from apps.inventory.models import StockLevel, StockMovement
from apps.inventory.services import record_stock_movement


class WarehouseStockItemSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(source="product.id", read_only=True)
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_of_measure = serializers.CharField(source="product.unit_of_measure", read_only=True)
    total_value = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = StockLevel
        fields = (
            "id",
            "product_id",
            "product_sku",
            "product_name",
            "unit_of_measure",
            "quantity",
            "average_cost",
            "total_value",
            "updated_at",
        )
        read_only_fields = fields


class StockMovementSerializer(serializers.ModelSerializer):
    product = TenantScopedPrimaryKeyRelatedField(queryset=Product.objects.all())
    from_warehouse = TenantScopedPrimaryKeyRelatedField(
        queryset=Warehouse.objects.all(),
        required=False,
        allow_null=True,
    )
    to_warehouse = TenantScopedPrimaryKeyRelatedField(
        queryset=Warehouse.objects.all(),
        required=False,
        allow_null=True,
    )
    supplier = TenantScopedPrimaryKeyRelatedField(
        queryset=Supplier.objects.all(),
        required=False,
        allow_null=True,
    )

    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    from_warehouse_name = serializers.CharField(source="from_warehouse.name", read_only=True, default=None)
    to_warehouse_name = serializers.CharField(source="to_warehouse.name", read_only=True, default=None)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True, default=None)
    created_by_email = serializers.CharField(source="created_by.email", read_only=True)

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "movement_type",
            "product",
            "product_sku",
            "product_name",
            "from_warehouse",
            "from_warehouse_name",
            "to_warehouse",
            "to_warehouse_name",
            "supplier",
            "supplier_name",
            "quantity",
            "unit_cost",
            "reference_number",
            "note",
            "created_by",
            "created_by_email",
            "timestamp",
            "created_at",
        )
        read_only_fields = ("id", "created_by", "created_at")

    def create(self, validated_data):
        request = self.context["request"]
        return record_stock_movement(
            tenant=request.user.tenant,
            user=request.user,
            movement_type=validated_data["movement_type"],
            product=validated_data["product"],
            quantity=validated_data["quantity"],
            from_warehouse=validated_data.get("from_warehouse"),
            to_warehouse=validated_data.get("to_warehouse"),
            supplier=validated_data.get("supplier"),
            unit_cost=validated_data.get("unit_cost"),
            reference_number=validated_data.get("reference_number", ""),
            note=validated_data.get("note", ""),
            timestamp=validated_data.get("timestamp"),
        )
