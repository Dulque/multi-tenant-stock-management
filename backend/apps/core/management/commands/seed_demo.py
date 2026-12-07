from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import Product, Supplier, Warehouse
from apps.inventory.models import StockMovement
from apps.inventory.services import record_stock_movement
from apps.tenants.models import Tenant


class Command(BaseCommand):
    help = "Seed a demo tenant with sample users, warehouses, suppliers, products, and movements."

    def handle(self, *args, **options):
        if Tenant.objects.filter(slug="acme-distribution").exists():
            self.stdout.write(self.style.WARNING("Demo tenant 'acme-distribution' already exists. Skipping."))
            return

        with transaction.atomic():
            tenant = Tenant.objects.create(
                name="Acme Distribution Co.",
                slug="acme-distribution",
                allow_negative_stock=False,
            )

            admin = User.objects.create_user(
                email="admin@acme.demo",
                password="DemoPassword123!",
                full_name="Alice Admin",
                tenant=tenant,
                role=User.Role.ADMIN,
            )
            manager = User.objects.create_user(
                email="manager@acme.demo",
                password="DemoPassword123!",
                full_name="Marcus Manager",
                tenant=tenant,
                role=User.Role.MANAGER,
            )
            staff = User.objects.create_user(
                email="staff@acme.demo",
                password="DemoPassword123!",
                full_name="Sam Staff",
                tenant=tenant,
                role=User.Role.STAFF,
            )

            wh_main = Warehouse.objects.create(
                tenant=tenant,
                name="Central Hub",
                code="WH-MAIN",
                location="Chicago, IL",
            )
            wh_west = Warehouse.objects.create(
                tenant=tenant,
                name="West Coast Fulfillment",
                code="WH-WEST",
                location="Reno, NV",
            )

            sup_tech = Supplier.objects.create(
                tenant=tenant,
                name="Apex Hardware Supply",
                contact_name="Elena Vance",
                email="orders@apexhardware.example",
                phone="+1-555-0101",
            )
            sup_pack = Supplier.objects.create(
                tenant=tenant,
                name="GreenBox Packaging",
                contact_name="Liam Chen",
                email="sales@greenbox.example",
                phone="+1-555-0102",
            )

            p1 = Product.objects.create(
                tenant=tenant,
                sku="LAP-PRO-15",
                name="ProBook 15 Laptop",
                category="Electronics",
                unit_of_measure="pcs",
                cost_price=Decimal("850.00"),
                selling_price=Decimal("1299.00"),
                reorder_level=Decimal("10.0000"),
                barcode="8901234560011",
            )
            p2 = Product.objects.create(
                tenant=tenant,
                sku="MON-4K-27",
                name="UltraSharp 27 4K Monitor",
                category="Electronics",
                unit_of_measure="pcs",
                cost_price=Decimal("320.00"),
                selling_price=Decimal("499.00"),
                reorder_level=Decimal("8.0000"),
                barcode="8901234560028",
            )
            p3 = Product.objects.create(
                tenant=tenant,
                sku="KBD-MECH-01",
                name="Tactile Mechanical Keyboard",
                category="Accessories",
                unit_of_measure="pcs",
                cost_price=Decimal("55.00"),
                selling_price=Decimal("110.00"),
                reorder_level=Decimal("15.0000"),
                barcode="8901234560035",
            )
            p4 = Product.objects.create(
                tenant=tenant,
                sku="BOX-CORR-LG",
                name="Heavy Duty Shipping Box (Large)",
                category="Packaging",
                unit_of_measure="pack",
                cost_price=Decimal("18.00"),
                selling_price=Decimal("35.00"),
                reorder_level=Decimal("25.0000"),
                barcode="8901234560042",
            )
            p5 = Product.objects.create(
                tenant=tenant,
                sku="CBL-USBC-2M",
                name="Braided USB-C Cable 2m",
                category="Accessories",
                unit_of_measure="pcs",
                cost_price=Decimal("6.50"),
                selling_price=Decimal("19.99"),
                reorder_level=Decimal("30.0000"),
                barcode="8901234560059",
            )

            mtype = StockMovement.MovementType
            record_stock_movement(
                tenant=tenant,
                user=manager,
                movement_type=mtype.PURCHASE_IN,
                product=p1,
                to_warehouse=wh_main,
                supplier=sup_tech,
                quantity=Decimal("20"),
                unit_cost=Decimal("840.00"),
                reference_number="PO-2026-001",
                note="Initial laptop batch",
            )
            record_stock_movement(
                tenant=tenant,
                user=manager,
                movement_type=mtype.PURCHASE_IN,
                product=p1,
                to_warehouse=wh_main,
                supplier=sup_tech,
                quantity=Decimal("10"),
                unit_cost=Decimal("900.00"),
                reference_number="PO-2026-004",
                note="Second batch at higher supplier cost",
            )
            record_stock_movement(
                tenant=tenant,
                user=manager,
                movement_type=mtype.TRANSFER,
                product=p1,
                from_warehouse=wh_main,
                to_warehouse=wh_west,
                quantity=Decimal("8"),
                reference_number="TR-2026-001",
                note="Stock West Coast hub",
            )
            record_stock_movement(
                tenant=tenant,
                user=staff,
                movement_type=mtype.SALE_OUT,
                product=p1,
                from_warehouse=wh_west,
                quantity=Decimal("3"),
                reference_number="SO-2026-101",
                note="Enterprise order",
            )
            record_stock_movement(
                tenant=tenant,
                user=manager,
                movement_type=mtype.PURCHASE_IN,
                product=p2,
                to_warehouse=wh_main,
                supplier=sup_tech,
                quantity=Decimal("6"),
                unit_cost=Decimal("320.00"),
                reference_number="PO-2026-002",
                note="Below reorder level to demo low-stock alert",
            )
            record_stock_movement(
                tenant=tenant,
                user=staff,
                movement_type=mtype.PURCHASE_IN,
                product=p3,
                to_warehouse=wh_main,
                supplier=sup_tech,
                quantity=Decimal("25"),
                unit_cost=Decimal("55.00"),
                reference_number="PO-2026-003",
            )
            record_stock_movement(
                tenant=tenant,
                user=staff,
                movement_type=mtype.PURCHASE_IN,
                product=p4,
                to_warehouse=wh_main,
                supplier=sup_pack,
                quantity=Decimal("20"),
                unit_cost=Decimal("18.00"),
                reference_number="PO-2026-005",
                note="Low stock packaging",
            )
            record_stock_movement(
                tenant=tenant,
                user=staff,
                movement_type=mtype.RETURN,
                product=p3,
                to_warehouse=wh_main,
                quantity=Decimal("2"),
                unit_cost=Decimal("55.00"),
                reference_number="RMA-2026-01",
                note="Unopened customer return",
            )
            # p5 intentionally has 0 stock to show 0-movement low-stock detection

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded demo tenant 'Acme Distribution Co.'\n"
                f"  Admin:   {admin.email} / DemoPassword123!\n"
                f"  Manager: {manager.email} / DemoPassword123!\n"
                f"  Staff:   {staff.email} / DemoPassword123!"
            )
        )
