from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.core.models import TenantAwareModel


class StockLevel(TenantAwareModel):
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.CASCADE,
        related_name="stock_levels",
    )
    warehouse = models.ForeignKey(
        "catalog.Warehouse",
        on_delete=models.CASCADE,
        related_name="stock_levels",
    )
    quantity = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0.0000"))
    average_cost = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0.0000"))

    class Meta:
        ordering = ["product__name", "warehouse__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "product", "warehouse"],
                name="uniq_stock_level_tenant_prod_wh",
            )
        ]
        indexes = [
            models.Index(fields=["tenant", "warehouse"]),
            models.Index(fields=["tenant", "product"]),
        ]

    @property
    def total_value(self) -> Decimal:
        if self.quantity <= Decimal("0"):
            return Decimal("0.00")
        return (self.quantity * self.average_cost).quantize(Decimal("0.01"))

    def __str__(self):
        return f"{self.product_id} @ {self.warehouse_id}: {self.quantity}"


class StockMovement(TenantAwareModel):
    class MovementType(models.TextChoices):
        PURCHASE_IN = "PURCHASE_IN", "Purchase In"
        SALE_OUT = "SALE_OUT", "Sale Out"
        TRANSFER = "TRANSFER", "Transfer"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"
        RETURN = "RETURN", "Return"

    movement_type = models.CharField(max_length=20, choices=MovementType.choices, db_index=True)
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="movements",
    )
    from_warehouse = models.ForeignKey(
        "catalog.Warehouse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outgoing_movements",
    )
    to_warehouse = models.ForeignKey(
        "catalog.Warehouse",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="incoming_movements",
    )
    supplier = models.ForeignKey(
        "catalog.Supplier",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements",
    )
    quantity = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0.0001"))],
    )
    unit_cost = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.0000"))],
    )
    reference_number = models.CharField(max_length=100, blank=True, default="", db_index=True)
    note = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stock_movements",
    )
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-timestamp", "-created_at"]
        indexes = [
            models.Index(fields=["tenant", "movement_type", "-timestamp"]),
            models.Index(fields=["tenant", "product", "-timestamp"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("StockMovement ledger entries are immutable and cannot be edited.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("StockMovement ledger entries are immutable and cannot be deleted.")

    def __str__(self):
        return f"{self.movement_type} {self.quantity} x {self.product_id}"
