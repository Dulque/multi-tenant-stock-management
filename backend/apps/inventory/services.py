from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import record_audit_log
from apps.catalog.models import Product, Supplier, Warehouse
from apps.inventory.models import StockLevel, StockMovement

QUANT_4 = Decimal("0.0001")


def compute_weighted_average_cost(
    *,
    old_qty: Decimal,
    old_wac: Decimal,
    added_qty: Decimal,
    incoming_cost: Decimal,
) -> Decimal:
    """
    Compute updated Weighted Average Cost (WAC) on inbound stock.
    Safely handles zero or negative starting balances without dividing by <= 0.
    """
    new_qty = old_qty + added_qty
    if new_qty <= Decimal("0"):
        return old_wac if old_wac > Decimal("0") else incoming_cost.quantize(QUANT_4, rounding=ROUND_HALF_UP)
    if old_qty <= Decimal("0"):
        return incoming_cost.quantize(QUANT_4, rounding=ROUND_HALF_UP)

    total_value = (old_qty * old_wac) + (added_qty * incoming_cost)
    return (total_value / new_qty).quantize(QUANT_4, rounding=ROUND_HALF_UP)


def _get_locked_stock_levels(tenant, product: Product, warehouse_ids: list) -> dict:
    """Lock StockLevel rows in deterministic warehouse_id order to avoid deadlocks."""
    unique_ids = sorted({wid for wid in warehouse_ids if wid is not None})
    levels = {}
    for wid in unique_ids:
        level, _ = StockLevel.objects.select_for_update().get_or_create(
            tenant=tenant,
            product=product,
            warehouse_id=wid,
            defaults={"quantity": Decimal("0.0000"), "average_cost": Decimal("0.0000")},
        )
        levels[wid] = level
    return levels


def _validate_tenant_and_active(*, tenant, product: Product, from_wh, to_wh, supplier):
    if product.tenant_id != tenant.id:
        raise ValidationError({"product": "Product does not belong to your company."})
    if not product.is_active:
        raise ValidationError({"product": "Cannot record stock movement for an inactive product."})

    for field_name, wh in (("from_warehouse", from_wh), ("to_warehouse", to_wh)):
        if wh is not None:
            if wh.tenant_id != tenant.id:
                raise ValidationError({field_name: "Warehouse does not belong to your company."})
            if not wh.is_active:
                raise ValidationError({field_name: "Cannot record movement for an inactive warehouse."})

    if supplier is not None:
        if supplier.tenant_id != tenant.id:
            raise ValidationError({"supplier": "Supplier does not belong to your company."})
        if not supplier.is_active:
            raise ValidationError({"supplier": "Cannot link an inactive supplier."})


def _validate_movement_shape(
    *,
    movement_type: str,
    from_wh: Warehouse | None,
    to_wh: Warehouse | None,
    supplier: Supplier | None,
    quantity: Decimal,
    unit_cost: Decimal | None,
):
    if quantity is None or quantity <= Decimal("0"):
        raise ValidationError({"quantity": "Quantity must be greater than zero."})
    if unit_cost is not None and unit_cost < Decimal("0"):
        raise ValidationError({"unit_cost": "Unit cost cannot be negative."})

    mtype = StockMovement.MovementType
    if movement_type == mtype.PURCHASE_IN:
        if to_wh is None:
            raise ValidationError({"to_warehouse": "Destination warehouse is required for PURCHASE_IN."})
        if from_wh is not None:
            raise ValidationError({"from_warehouse": "Source warehouse must be empty for PURCHASE_IN."})
        if unit_cost is None:
            raise ValidationError({"unit_cost": "Unit cost is required for PURCHASE_IN."})
    elif movement_type == mtype.RETURN:
        if to_wh is None:
            raise ValidationError({"to_warehouse": "Destination warehouse is required for RETURN."})
        if from_wh is not None:
            raise ValidationError({"from_warehouse": "Source warehouse must be empty for RETURN."})
        if supplier is not None:
            raise ValidationError({"supplier": "Supplier is only applicable to PURCHASE_IN movements."})
    elif movement_type == mtype.SALE_OUT:
        if from_wh is None:
            raise ValidationError({"from_warehouse": "Source warehouse is required for SALE_OUT."})
        if to_wh is not None:
            raise ValidationError({"to_warehouse": "Destination warehouse must be empty for SALE_OUT."})
        if supplier is not None:
            raise ValidationError({"supplier": "Supplier is only applicable to PURCHASE_IN movements."})
    elif movement_type == mtype.TRANSFER:
        if from_wh is None or to_wh is None:
            raise ValidationError("Both from_warehouse and to_warehouse are required for TRANSFER.")
        if from_wh.id == to_wh.id:
            raise ValidationError("Source and destination warehouses must be different for TRANSFER.")
        if supplier is not None:
            raise ValidationError({"supplier": "Supplier is only applicable to PURCHASE_IN movements."})
    elif movement_type == mtype.ADJUSTMENT:
        if (from_wh is None and to_wh is None) or (from_wh is not None and to_wh is not None):
            raise ValidationError(
                "ADJUSTMENT requires exactly one warehouse: to_warehouse (increase) or from_warehouse (decrease)."
            )
        if supplier is not None:
            raise ValidationError({"supplier": "Supplier is only applicable to PURCHASE_IN movements."})
    else:
        raise ValidationError({"movement_type": f"Unsupported movement type: {movement_type}"})


@transaction.atomic
def record_stock_movement(
    *,
    tenant,
    user,
    movement_type: str,
    product: Product,
    quantity: Decimal,
    from_warehouse: Warehouse | None = None,
    to_warehouse: Warehouse | None = None,
    supplier: Supplier | None = None,
    unit_cost: Decimal | None = None,
    reference_number: str = "",
    note: str = "",
    timestamp=None,
) -> StockMovement:
    """
    Atomically validate and record an immutable StockMovement, update StockLevel(s)
    with row-level locking, recalculate Weighted Average Cost, and write an AuditLog.
    """
    # Lock tenant and product rows so concurrent operations on this product serialize cleanly.
    locked_tenant = type(tenant).objects.select_for_update().get(pk=tenant.pk)
    locked_product = Product.objects.select_for_update().get(pk=product.pk)

    _validate_tenant_and_active(
        tenant=locked_tenant,
        product=locked_product,
        from_wh=from_warehouse,
        to_wh=to_warehouse,
        supplier=supplier,
    )
    _validate_movement_shape(
        movement_type=movement_type,
        from_wh=from_warehouse,
        to_wh=to_warehouse,
        supplier=supplier,
        quantity=quantity,
        unit_cost=unit_cost,
    )

    wh_ids = []
    if from_warehouse is not None:
        wh_ids.append(from_warehouse.id)
    if to_warehouse is not None:
        wh_ids.append(to_warehouse.id)

    levels = _get_locked_stock_levels(locked_tenant, locked_product, wh_ids)

    effective_cost = unit_cost
    mtype = StockMovement.MovementType

    if movement_type == mtype.PURCHASE_IN:
        to_level = levels[to_warehouse.id]
        to_level.average_cost = compute_weighted_average_cost(
            old_qty=to_level.quantity,
            old_wac=to_level.average_cost,
            added_qty=quantity,
            incoming_cost=unit_cost,
        )
        to_level.quantity = (to_level.quantity + quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
        to_level.save(update_fields=["quantity", "average_cost", "updated_at"])

    elif movement_type == mtype.RETURN:
        to_level = levels[to_warehouse.id]
        if effective_cost is None:
            effective_cost = (
                to_level.average_cost if to_level.average_cost > Decimal("0") else locked_product.cost_price
            )
        to_level.average_cost = compute_weighted_average_cost(
            old_qty=to_level.quantity,
            old_wac=to_level.average_cost,
            added_qty=quantity,
            incoming_cost=effective_cost,
        )
        to_level.quantity = (to_level.quantity + quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
        to_level.save(update_fields=["quantity", "average_cost", "updated_at"])

    elif movement_type == mtype.SALE_OUT:
        from_level = levels[from_warehouse.id]
        new_qty = (from_level.quantity - quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
        if not locked_tenant.allow_negative_stock and new_qty < Decimal("0"):
            raise ValidationError(
                {
                    "quantity": (
                        f"Insufficient stock in {from_warehouse.code}: "
                        f"available {from_level.quantity}, requested {quantity}."
                    )
                }
            )
        if effective_cost is None:
            effective_cost = from_level.average_cost
        from_level.quantity = new_qty
        from_level.save(update_fields=["quantity", "updated_at"])

    elif movement_type == mtype.TRANSFER:
        from_level = levels[from_warehouse.id]
        to_level = levels[to_warehouse.id]

        new_from_qty = (from_level.quantity - quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
        if not locked_tenant.allow_negative_stock and new_from_qty < Decimal("0"):
            raise ValidationError(
                {
                    "quantity": (
                        f"Insufficient stock in {from_warehouse.code} for transfer: "
                        f"available {from_level.quantity}, requested {quantity}."
                    )
                }
            )

        transfer_unit_cost = (
            from_level.average_cost if from_level.average_cost > Decimal("0") else locked_product.cost_price
        )
        if effective_cost is None:
            effective_cost = transfer_unit_cost

        from_level.quantity = new_from_qty
        from_level.save(update_fields=["quantity", "updated_at"])

        to_level.average_cost = compute_weighted_average_cost(
            old_qty=to_level.quantity,
            old_wac=to_level.average_cost,
            added_qty=quantity,
            incoming_cost=transfer_unit_cost,
        )
        to_level.quantity = (to_level.quantity + quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
        to_level.save(update_fields=["quantity", "average_cost", "updated_at"])

    elif movement_type == mtype.ADJUSTMENT:
        if from_warehouse is not None:
            from_level = levels[from_warehouse.id]
            new_qty = (from_level.quantity - quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
            if not locked_tenant.allow_negative_stock and new_qty < Decimal("0"):
                raise ValidationError(
                    {
                        "quantity": (
                            f"Adjustment would result in negative stock in {from_warehouse.code}: "
                            f"available {from_level.quantity}, reduction {quantity}."
                        )
                    }
                )
            if effective_cost is None:
                effective_cost = from_level.average_cost
            from_level.quantity = new_qty
            from_level.save(update_fields=["quantity", "updated_at"])
        else:
            to_level = levels[to_warehouse.id]
            if effective_cost is None:
                effective_cost = (
                    to_level.average_cost if to_level.average_cost > Decimal("0") else locked_product.cost_price
                )
            to_level.average_cost = compute_weighted_average_cost(
                old_qty=to_level.quantity,
                old_wac=to_level.average_cost,
                added_qty=quantity,
                incoming_cost=effective_cost,
            )
            to_level.quantity = (to_level.quantity + quantity).quantize(QUANT_4, rounding=ROUND_HALF_UP)
            to_level.save(update_fields=["quantity", "average_cost", "updated_at"])

    movement = StockMovement.objects.create(
        tenant=locked_tenant,
        movement_type=movement_type,
        product=locked_product,
        from_warehouse=from_warehouse,
        to_warehouse=to_warehouse,
        supplier=supplier,
        quantity=quantity.quantize(QUANT_4, rounding=ROUND_HALF_UP),
        unit_cost=effective_cost.quantize(QUANT_4, rounding=ROUND_HALF_UP) if effective_cost is not None else None,
        reference_number=reference_number.strip(),
        note=note.strip(),
        created_by=user,
        timestamp=timestamp or timezone.now(),
    )

    record_audit_log(
        tenant=locked_tenant,
        actor=user,
        action="STOCK_MOVEMENT_CREATED",
        target_type="StockMovement",
        target_id=movement.id,
        metadata={
            "movement_type": movement.movement_type,
            "product_sku": locked_product.sku,
            "quantity": str(movement.quantity),
            "unit_cost": str(movement.unit_cost) if movement.unit_cost is not None else None,
            "from_warehouse": from_warehouse.code if from_warehouse else None,
            "to_warehouse": to_warehouse.code if to_warehouse else None,
            "reference_number": movement.reference_number,
        },
    )

    return movement
