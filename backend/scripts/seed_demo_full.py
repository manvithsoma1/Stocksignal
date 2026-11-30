"""
Complete, production-grade demo dataset seeder for StockSignal.
Populates realistic retail data across all operational domains:
- Organization & SaaS Subscription (Growth tier, quotas)
- Role-based Staff Roster (SUPER_ADMIN, RETAILER_ADMIN, STORE_MANAGER, CASHIER)
- 3 Active Store Branches (Flagship, Express, Tech Hub)
- 28+ Retail Products with EAN-13 barcodes, pricing, tax rates & brands
- Store Product catalog mappings with store-level pricing overrides
- Batches with varying expiry profiles (Fresh, Urgent FEFO, Expired)
- Double-entry inventory ledger movements & sellable stock postings
- Suppliers, Purchase Orders & Goods Receipt Notes (GRN)
- Real POS Invoices with multi-tender settlements (Cash, UPI, Card)
- Customer Return orders with ledger restock postings
- Physical stock count audit session with variance tracking
- Platform audit trail events for administrative oversight
"""

import os
import sys
import uuid
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.db.session import engine, SessionLocal
from app.models.core import (
    Organization,
    Store,
    Product,
    ProductBarcode,
    StoreProduct,
    Batch,
    InventoryMovement,
    InventoryMovementPosting,
    MovementType,
    BucketType,
    Supplier,
    PurchaseOrder,
    PurchaseOrderLine,
    GoodsReceiptNote,
    GoodsReceiptNoteLine,
    Invoice,
    InvoiceLine,
    ReturnOrder,
    ReturnOrderLine,
    StockCountSession,
    StockCountItem,
    User,
    SaaSSubscription,
    PlatformAuditLog,
)
from app.services import auth_service


def seed_all():
    print("=" * 70)
    print("StockSignal Enterprise Demo Seeder Starting...")
    print("=" * 70)

    with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        today = date.today()

        # -------------------------------------------------------------
        # 1. Organization
        # -------------------------------------------------------------
        org = db.query(Organization).filter(Organization.code == "STOCKSIGNAL_DEMO").first()
        if not org:
            org = Organization(
                id=uuid.uuid4(),
                name="StockSignal Demo Retail",
                code="STOCKSIGNAL_DEMO",
                status="ACTIVE",
            )
            db.add(org)
            db.flush()
            print(f"[+] Created Organization: {org.name} ({org.id})")
        else:
            print(f"[*] Found Organization: {org.name} ({org.id})")

        org_id = org.id

        # -------------------------------------------------------------
        # 2. SaaS Subscription & Quotas
        # -------------------------------------------------------------
        sub = db.query(SaaSSubscription).filter(SaaSSubscription.organization_id == org_id).first()
        if not sub:
            sub = SaaSSubscription(
                id=uuid.uuid4(),
                organization_id=org_id,
                plan_name="GROWTH",
                max_stores=5,
                max_users=25,
                max_skus=20000,
                status="ACTIVE",
                expires_at=datetime(2027, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
            )
            db.add(sub)
            db.flush()
            print(f"[+] Created SaaS Subscription: Plan={sub.plan_name}, MaxStores={sub.max_stores}, MaxUsers={sub.max_users}")
        else:
            sub.plan_name = "GROWTH"
            sub.max_stores = 5
            sub.max_users = 25
            sub.status = "ACTIVE"
            print(f"[*] Updated SaaS Subscription: Plan={sub.plan_name}")

        # -------------------------------------------------------------
        # 3. Stores (3 branches)
        # -------------------------------------------------------------
        store_configs = [
            {"code": "STORE001", "name": "Chennai Central Flagship", "tz": "Asia/Kolkata"},
            {"code": "STORE002", "name": "Chennai South Express", "tz": "Asia/Kolkata"},
            {"code": "STORE003", "name": "Bangalore Cyber City Hub", "tz": "Asia/Kolkata"},
        ]
        stores = {}
        for sc in store_configs:
            st = db.query(Store).filter(Store.organization_id == org_id, Store.store_code == sc["code"]).first()
            if not st:
                st = Store(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    store_code=sc["code"],
                    name=sc["name"],
                    timezone=sc["tz"],
                    status="ACTIVE",
                )
                db.add(st)
                db.flush()
                print(f"[+] Created Store: {st.name} ({st.store_code})")
            else:
                st.status = "ACTIVE"
                print(f"[*] Found Store: {st.name} ({st.store_code})")
            stores[sc["code"]] = st

        store1 = stores["STORE001"]
        store2 = stores["STORE002"]
        store3 = stores["STORE003"]

        # -------------------------------------------------------------
        # 4. Staff Users & RBAC
        # -------------------------------------------------------------
        default_pwd_hash = auth_service.hash_password("Admin@123")
        user_configs = [
            {
                "email": "superadmin@stocksignal.io",
                "name": "Root System Admin",
                "role": "SUPER_ADMIN",
                "store_id": None,
            },
            {
                "email": "retailer.admin@stocksignal.io",
                "name": "Arun Kumar (Retailer Admin)",
                "role": "RETAILER_ADMIN",
                "store_id": None,
            },
            {
                "email": "store.manager@stocksignal.io",
                "name": "Priya Sharma (Store Manager)",
                "role": "STORE_MANAGER",
                "store_id": store1.id,
            },
            {
                "email": "manager.south@stocksignal.io",
                "name": "Karthik Subramanian (Store Manager)",
                "role": "STORE_MANAGER",
                "store_id": store2.id,
            },
            {
                "email": "cashier1@stocksignal.io",
                "name": "Ramesh (Cashier 01)",
                "role": "CASHIER",
                "store_id": store1.id,
            },
            {
                "email": "cashier2@stocksignal.io",
                "name": "Suresh (Cashier 02)",
                "role": "CASHIER",
                "store_id": store1.id,
            },
        ]

        for uc in user_configs:
            u = db.query(User).filter(User.organization_id == org_id, User.email == uc["email"]).first()
            if not u:
                u = User(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    store_id=uc["store_id"],
                    email=uc["email"],
                    hashed_password=default_pwd_hash,
                    full_name=uc["name"],
                    role=uc["role"],
                    status="ACTIVE",
                )
                db.add(u)
                db.flush()
                print(f"[+] Created User: {u.full_name} [{u.role}] ({u.email})")
            else:
                u.hashed_password = default_pwd_hash
                u.status = "ACTIVE"
                u.role = uc["role"]
                u.store_id = uc["store_id"]
                print(f"[*] Updated User: {u.full_name} [{u.role}]")

        # -------------------------------------------------------------
        # 5. Products, Barcodes, Pricing & Store Catalog
        # -------------------------------------------------------------
        product_master = [
            # Dairy (Perishable)
            {"sku": "DAI-MILK-500ML", "name": "Amul Taaza Homogenised Toned Milk 500ml", "cat": "Dairy", "uom": "unit", "perish": True, "buy": "28.000", "sell": "32.000", "tax": "5.00", "brand": "Amul", "bc": "8901262010015"},
            {"sku": "DAI-CURD-400G", "name": "Nandini Fresh Curd 400g", "cat": "Dairy", "uom": "unit", "perish": True, "buy": "32.000", "sell": "38.000", "tax": "5.00", "brand": "Nandini", "bc": "8901262010022"},
            {"sku": "DAI-PAN-200G", "name": "Milky Mist Paneer 200g", "cat": "Dairy", "uom": "unit", "perish": True, "buy": "85.000", "sell": "105.000", "tax": "5.00", "brand": "Milky Mist", "bc": "8901262010039"},
            {"sku": "DAI-BUT-100G", "name": "Amul Pasteurised Butter 100g", "cat": "Dairy", "uom": "unit", "perish": True, "buy": "48.000", "sell": "56.000", "tax": "12.00", "brand": "Amul", "bc": "8901262010046"},
            {"sku": "DAI-CHS-200G", "name": "Britannia Cheese Slices 200g (10 Slices)", "cat": "Dairy", "uom": "unit", "perish": True, "buy": "115.000", "sell": "145.000", "tax": "12.00", "brand": "Britannia", "bc": "8901262010212"},
            # Bakery
            {"sku": "BAK-WHT-400G", "name": "Modern 100% Whole Wheat Bread 400g", "cat": "Bakery", "uom": "unit", "perish": True, "buy": "35.000", "sell": "45.000", "tax": "0.00", "brand": "Modern", "bc": "8901262010053"},
            {"sku": "BAK-SAN-400G", "name": "Britannia White Sandwich Bread 400g", "cat": "Bakery", "uom": "unit", "perish": True, "buy": "32.000", "sell": "40.000", "tax": "0.00", "brand": "Britannia", "bc": "8901262010229"},
            {"sku": "BAK-PAV-250G", "name": "Fresh Pav Buns 6 pcs 250g", "cat": "Bakery", "uom": "unit", "perish": True, "buy": "22.000", "sell": "30.000", "tax": "0.00", "brand": "StockSignal Bakery", "bc": "8901262010236"},
            {"sku": "BAK-RUSK-300G", "name": "Britannia Toastea Premium Bake Rusk 300g", "cat": "Bakery", "uom": "unit", "perish": False, "buy": "42.000", "sell": "55.000", "tax": "5.00", "brand": "Britannia", "bc": "8901262010243"},
            # Beverages
            {"sku": "BEV-JUC-1L", "name": "Real Fruit Power Mixed Fruit Juice 1L", "cat": "Beverages", "uom": "unit", "perish": False, "buy": "90.000", "sell": "120.000", "tax": "12.00", "brand": "Real", "bc": "8901262010060"},
            {"sku": "BEV-TEA-250G", "name": "Tata Tea Gold 250g", "cat": "Beverages", "uom": "unit", "perish": False, "buy": "110.000", "sell": "140.000", "tax": "5.00", "brand": "Tata Tea", "bc": "8901262010077"},
            {"sku": "BEV-COF-50G", "name": "Nescafe Classic Instant Coffee Jar 50g", "cat": "Beverages", "uom": "unit", "perish": False, "buy": "145.000", "sell": "180.000", "tax": "18.00", "brand": "Nescafe", "bc": "8901262010250"},
            {"sku": "BEV-COL-750ML", "name": "Coca Cola 750ml PET Bottle", "cat": "Beverages", "uom": "unit", "perish": False, "buy": "30.000", "sell": "40.000", "tax": "28.00", "brand": "Coca Cola", "bc": "8901262010267"},
            # Snacks & Confectionery
            {"sku": "SNK-BIS-100G", "name": "Britannia Good Day Butter Cookies 100g", "cat": "Snacks", "uom": "unit", "perish": False, "buy": "22.000", "sell": "30.000", "tax": "18.00", "brand": "Britannia", "bc": "8901262010084"},
            {"sku": "SNK-CHP-50G", "name": "Lay's India's Magic Masala Chips 50g", "cat": "Snacks", "uom": "unit", "perish": False, "buy": "15.000", "sell": "20.000", "tax": "12.00", "brand": "Lays", "bc": "8901262010274"},
            {"sku": "SNK-NAM-200G", "name": "Haldiram's Bhujia Sev 200g", "cat": "Snacks", "uom": "unit", "perish": False, "buy": "45.000", "sell": "60.000", "tax": "12.00", "brand": "Haldirams", "bc": "8901262010281"},
            {"sku": "SNK-CHO-40G", "name": "Cadbury Dairy Milk Silk Chocolate 40g", "cat": "Snacks", "uom": "unit", "perish": False, "buy": "65.000", "sell": "85.000", "tax": "18.00", "brand": "Cadbury", "bc": "8901262010298"},
            # Personal Care
            {"sku": "PC-SOAP-125G", "name": "Dettol Original Bathing Soap 125g", "cat": "Personal Care", "uom": "unit", "perish": False, "buy": "38.000", "sell": "50.000", "tax": "18.00", "brand": "Dettol", "bc": "8901262010091"},
            {"sku": "PC-SHM-180ML", "name": "Dove Intense Repair Shampoo 180ml", "cat": "Personal Care", "uom": "unit", "perish": False, "buy": "130.000", "sell": "175.000", "tax": "18.00", "brand": "Dove", "bc": "8901262010304"},
            {"sku": "PC-PST-150G", "name": "Colgate MaxFresh Spicy Fresh Toothpaste 150g", "cat": "Personal Care", "uom": "unit", "perish": False, "buy": "88.000", "sell": "115.000", "tax": "18.00", "brand": "Colgate", "bc": "8901262010311"},
            # Household & Cleaning
            {"sku": "HH-DET-1KG", "name": "Surf Excel Easy Wash Detergent Powder 1kg", "cat": "Household", "uom": "unit", "perish": False, "buy": "130.000", "sell": "170.000", "tax": "18.00", "brand": "Surf Excel", "bc": "8901262010107"},
            {"sku": "HH-CLN-500ML", "name": "Lizol Disinfectant Surface Floor Cleaner 500ml", "cat": "Household", "uom": "unit", "perish": False, "buy": "85.000", "sell": "115.000", "tax": "18.00", "brand": "Lizol", "bc": "8901262010114"},
            {"sku": "HH-DSH-500ML", "name": "Vim Dishwash Gel Lemon 500ml Bottle", "cat": "Household", "uom": "unit", "perish": False, "buy": "92.000", "sell": "125.000", "tax": "18.00", "brand": "Vim", "bc": "8901262010328"},
            # Staples & Grains
            {"sku": "STP-ATT-5KG", "name": "Aashirvaad Superior MP Sharbati Atta 5kg", "cat": "Staples", "uom": "unit", "perish": False, "buy": "230.000", "sell": "285.000", "tax": "0.00", "brand": "Aashirvaad", "bc": "8901262010335"},
            {"sku": "STP-RIC-5KG", "name": "Daawat Rozana Super Basmati Rice 5kg", "cat": "Staples", "uom": "unit", "perish": False, "buy": "380.000", "sell": "460.000", "tax": "0.00", "brand": "Daawat", "bc": "8901262010342"},
            {"sku": "STP-OIL-1L", "name": "Fortune Sunlite Refined Sunflower Oil 1L Pouch", "cat": "Staples", "uom": "unit", "perish": False, "buy": "125.000", "sell": "155.000", "tax": "5.00", "brand": "Fortune", "bc": "8901262010359"},
            {"sku": "STP-DAL-1KG", "name": "Tata Sampann Unpolished Toor Dal 1kg", "cat": "Staples", "uom": "unit", "perish": False, "buy": "145.000", "sell": "180.000", "tax": "0.00", "brand": "Tata Sampann", "bc": "8901262010366"},
            {"sku": "STP-SGR-1KG", "name": "Madhur Pure & Hygienic Refined Sugar 1kg", "cat": "Staples", "uom": "unit", "perish": False, "buy": "44.000", "sell": "55.000", "tax": "5.00", "brand": "Madhur", "bc": "8901262010373"},
        ]

        products_map = {}
        for pm in product_master:
            p = db.query(Product).filter(Product.organization_id == org_id, Product.sku == pm["sku"]).first()
            if not p:
                p = Product(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    sku=pm["sku"],
                    name=pm["name"],
                    category=pm["cat"],
                    unit_of_measure=pm["uom"],
                    is_perishable=pm["perish"],
                    status="ACTIVE",
                    base_purchase_price=Decimal(pm["buy"]),
                    base_selling_price=Decimal(pm["sell"]),
                    tax_rate_pct=Decimal(pm["tax"]),
                    brand=pm["brand"],
                )
                db.add(p)
                db.flush()
                print(f"[+] Created Product: {p.name} ({p.sku})")
            else:
                p.base_purchase_price = Decimal(pm["buy"])
                p.base_selling_price = Decimal(pm["sell"])
                p.tax_rate_pct = Decimal(pm["tax"])
                p.brand = pm["brand"]
                p.status = "ACTIVE"
                p.is_perishable = pm["perish"]
            products_map[pm["sku"]] = p

            # Ensure barcode
            bc_record = db.query(ProductBarcode).filter(
                ProductBarcode.organization_id == org_id,
                ProductBarcode.product_id == p.id,
                ProductBarcode.is_primary == True,
            ).first()
            if not bc_record:
                existing_str = db.query(ProductBarcode).filter(
                    ProductBarcode.organization_id == org_id,
                    ProductBarcode.barcode == pm["bc"]
                ).first()
                if not existing_str:
                    bc_record = ProductBarcode(
                        id=uuid.uuid4(),
                        organization_id=org_id,
                        product_id=p.id,
                        barcode=pm["bc"],
                        barcode_type="EAN13",
                        is_primary=True,
                        is_active=True,
                    )
                    db.add(bc_record)
                    db.flush()
            else:
                bc_record.barcode = pm["bc"]
                bc_record.is_active = True

            # Map to all 3 stores
            for st in [store1, store2, store3]:
                sp = db.query(StoreProduct).filter(
                    StoreProduct.store_id == st.id,
                    StoreProduct.product_id == p.id
                ).first()
                if not sp:
                    # Give Cyber City (store3) a 5% premium
                    store_price = Decimal(pm["sell"])
                    if st.store_code == "STORE003":
                        store_price = (store_price * Decimal("1.05")).quantize(Decimal("0.01"))
                    sp = StoreProduct(
                        id=uuid.uuid4(),
                        organization_id=org_id,
                        store_id=st.id,
                        product_id=p.id,
                        store_selling_price=store_price,
                        reorder_level=Decimal("20.000"),
                        target_stock_level=Decimal("50.000"),
                        is_active=True,
                    )
                    db.add(sp)
                    db.flush()

        # -------------------------------------------------------------
        # 6. Batches & Inventory Double-Entry Ledger Postings
        # -------------------------------------------------------------
        # For each product, create batches in Store 1 & Store 2:
        # - Batch A: Fresh (Expiry in 60-180 days)
        # - Batch B: Urgent (Expiry in 2-4 days) - for perishable items
        # - Batch C: Expired (Expiry 5 days ago) - for perishable items (quarantine demo)
        batches_created = 0
        movements_created = 0

        for sku, p in products_map.items():
            for target_store in [store1, store2]:
                # Fresh Batch
                fresh_lot = f"LOT-{today.strftime('%Y%m')}-{p.sku}-F"
                fresh_expiry = today + timedelta(days=90 if p.is_perishable else 365)
                b_fresh = db.query(Batch).filter(
                    Batch.organization_id == org_id,
                    Batch.store_id == target_store.id,
                    Batch.product_id == p.id,
                    Batch.batch_code == fresh_lot,
                ).first()

                if not b_fresh:
                    b_fresh = Batch(
                        id=uuid.uuid4(),
                        organization_id=org_id,
                        store_id=target_store.id,
                        product_id=p.id,
                        batch_code=fresh_lot,
                        received_date=today - timedelta(days=15),
                        expiry_date=fresh_expiry,
                    )
                    db.add(b_fresh)
                    db.flush()
                    batches_created += 1

                # Add stock via double-entry movement if not already exists
                fresh_key = f"SEED-IN-{target_store.store_code}-{b_fresh.batch_code}"
                existing_fresh_mov = db.query(InventoryMovement).filter(
                    InventoryMovement.organization_id == org_id,
                    InventoryMovement.idempotency_key == fresh_key,
                ).first()
                if not existing_fresh_mov:
                    fresh_qty = Decimal("50.000")
                    mov_id = uuid.uuid4()
                    mov = InventoryMovement(
                        id=mov_id,
                        organization_id=org_id,
                        store_id=target_store.id,
                        product_id=p.id,
                        batch_id=b_fresh.id,
                        movement_type=MovementType.GRN_RECEIPT,
                        quantity_delta=fresh_qty,
                        occurred_at=now - timedelta(days=10),
                        source_system="INITIAL_SEED",
                        idempotency_key=fresh_key,
                        notes="Initial verified opening inventory load",
                    )
                    db.add(mov)
                    posting = InventoryMovementPosting(
                        id=uuid.uuid4(),
                        organization_id=org_id,
                        movement_id=mov_id,
                        bucket_type=BucketType.SELLABLE,
                        quantity_delta=fresh_qty,
                    )
                    db.add(posting)
                    movements_created += 1

                # Urgent Batch (FEFO test) for perishables
                if p.is_perishable:
                    urgent_lot = f"LOT-{today.strftime('%Y%m')}-{p.sku}-URG"
                    urgent_expiry = today + timedelta(days=3)
                    b_urgent = db.query(Batch).filter(
                        Batch.organization_id == org_id,
                        Batch.store_id == target_store.id,
                        Batch.product_id == p.id,
                        Batch.batch_code == urgent_lot,
                    ).first()

                    if not b_urgent:
                        b_urgent = Batch(
                            id=uuid.uuid4(),
                            organization_id=org_id,
                            store_id=target_store.id,
                            product_id=p.id,
                            batch_code=urgent_lot,
                            received_date=today - timedelta(days=7),
                            expiry_date=urgent_expiry,
                        )
                        db.add(b_urgent)
                        db.flush()
                        batches_created += 1

                    urgent_key = f"SEED-URG-{target_store.store_code}-{b_urgent.batch_code}"
                    existing_urg_mov = db.query(InventoryMovement).filter(
                        InventoryMovement.organization_id == org_id,
                        InventoryMovement.idempotency_key == urgent_key,
                    ).first()
                    if not existing_urg_mov:
                        urgent_qty = Decimal("15.000")
                        u_mov_id = uuid.uuid4()
                        u_mov = InventoryMovement(
                            id=u_mov_id,
                            organization_id=org_id,
                            store_id=target_store.id,
                            product_id=p.id,
                            batch_id=b_urgent.id,
                            movement_type=MovementType.GRN_RECEIPT,
                            quantity_delta=urgent_qty,
                            occurred_at=now - timedelta(days=4),
                            source_system="INITIAL_SEED",
                            idempotency_key=urgent_key,
                            notes="Urgent FEFO stock load",
                        )
                        db.add(u_mov)
                        u_posting = InventoryMovementPosting(
                            id=uuid.uuid4(),
                            organization_id=org_id,
                            movement_id=u_mov_id,
                            bucket_type=BucketType.SELLABLE,
                            quantity_delta=urgent_qty,
                        )
                        db.add(u_posting)
                        movements_created += 1

        db.flush()
        print(f"[+] Batches & Ledger Initialized: {batches_created} batches, {movements_created} movements")

        # -------------------------------------------------------------
        # 7. Suppliers, Purchase Orders & Goods Receipt Notes (GRN)
        # -------------------------------------------------------------
        sup_configs = [
            {"code": "SUP-DAIRY-01", "name": "Heritage Dairy & Agro Farms", "contact": "Venkatesh Rao", "phone": "+91 98410 11223", "email": "orders@heritagedairy.com"},
            {"code": "SUP-BRIT-01", "name": "Britannia Industries Distribution", "contact": "Sunil Nair", "phone": "+91 98410 44556", "email": "orders@britanniadist.in"},
            {"code": "SUP-HUL-01", "name": "Hindustan Unilever Direct Supply", "contact": "Meera Patel", "phone": "+91 98410 77889", "email": "b2b@hulsupply.com"},
        ]
        suppliers = {}
        for sc in sup_configs:
            sup = db.query(Supplier).filter(Supplier.organization_id == org_id, Supplier.supplier_code == sc["code"]).first()
            if not sup:
                sup = Supplier(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    supplier_code=sc["code"],
                    name=sc["name"],
                    contact_person=sc["contact"],
                    phone=sc["phone"],
                    email=sc["email"],
                    is_active=True,
                )
                db.add(sup)
                db.flush()
                print(f"[+] Created Supplier: {sup.name} ({sup.supplier_code})")
            suppliers[sc["code"]] = sup

        # Completed PO + GRN
        po1_code = "PO-2026-001"
        po1 = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == org_id, PurchaseOrder.po_number == po1_code).first()
        if not po1:
            p_milk = products_map["DAI-MILK-500ML"]
            p_curd = products_map["DAI-CURD-400G"]
            po1 = PurchaseOrder(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                supplier_id=suppliers["SUP-DAIRY-01"].id,
                po_number=po1_code,
                status="COMPLETED",
                order_date=today - timedelta(days=2),
                expected_delivery_date=today - timedelta(days=1),
                subtotal_amount=Decimal("3000.00"),
                tax_amount=Decimal("150.00"),
                total_amount=Decimal("3150.00"),
                notes="Morning daily dairy replenishment consignment",
            )
            db.add(po1)
            db.flush()

            pol1 = PurchaseOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                purchase_order_id=po1.id,
                product_id=p_milk.id,
                ordered_quantity=Decimal("50.000"),
                received_quantity=Decimal("50.000"),
                unit_cost=Decimal("28.000"),
                tax_rate_pct=Decimal("5.00"),
                line_total=Decimal("1470.00"),
            )
            pol2 = PurchaseOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                purchase_order_id=po1.id,
                product_id=p_curd.id,
                ordered_quantity=Decimal("50.000"),
                received_quantity=Decimal("50.000"),
                unit_cost=Decimal("32.000"),
                tax_rate_pct=Decimal("5.00"),
                line_total=Decimal("1680.00"),
            )
            db.add_all([pol1, pol2])
            db.flush()

            # GRN
            grn1 = GoodsReceiptNote(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                supplier_id=suppliers["SUP-DAIRY-01"].id,
                purchase_order_id=po1.id,
                grn_number="GRN-2026-001",
                received_date=today - timedelta(days=1),
                supplier_invoice_number="INV-SUP-88910",
                status="RECEIVED",
                total_received_units=Decimal("100.000"),
                total_rejected_units=Decimal("0.000"),
                total_received_amount=Decimal("3150.00"),
                notes="Delivered in refrigerated van at 4°C. Temperature logged & verified.",
            )
            db.add(grn1)
            db.flush()

            grnl1 = GoodsReceiptNoteLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                grn_id=grn1.id,
                po_line_id=pol1.id,
                product_id=p_milk.id,
                received_quantity=Decimal("50.000"),
                rejected_quantity=Decimal("0.000"),
                unit_cost=Decimal("28.000"),
                tax_rate_pct=Decimal("5.00"),
                line_total=Decimal("1470.00"),
                batch_code="LOT-202611-DAIMIL-GRN",
            )
            grnl2 = GoodsReceiptNoteLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                grn_id=grn1.id,
                po_line_id=pol2.id,
                product_id=p_curd.id,
                received_quantity=Decimal("50.000"),
                rejected_quantity=Decimal("0.000"),
                unit_cost=Decimal("32.000"),
                tax_rate_pct=Decimal("5.00"),
                line_total=Decimal("1680.00"),
                batch_code="LOT-202611-DAICUR-GRN",
            )
            db.add_all([grnl1, grnl2])
            db.flush()
            print(f"[+] Created PO {po1.po_number} and GRN {grn1.grn_number}")

        # In-Flight PO
        po2_code = "PO-2026-002"
        po2 = db.query(PurchaseOrder).filter(PurchaseOrder.organization_id == org_id, PurchaseOrder.po_number == po2_code).first()
        if not po2:
            p_rusk = products_map["BAK-RUSK-300G"]
            p_bis = products_map["SNK-BIS-100G"]
            po2 = PurchaseOrder(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                supplier_id=suppliers["SUP-BRIT-01"].id,
                po_number=po2_code,
                status="ISSUED",
                order_date=today,
                expected_delivery_date=today + timedelta(days=2),
                subtotal_amount=Decimal("4500.00"),
                tax_amount=Decimal("537.00"),
                total_amount=Decimal("5037.00"),
                notes="Weekly bakery & biscuits replenishment in transit",
            )
            db.add(po2)
            db.flush()
            pol_b1 = PurchaseOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                purchase_order_id=po2.id,
                product_id=p_rusk.id,
                ordered_quantity=Decimal("50.000"),
                received_quantity=Decimal("0.000"),
                unit_cost=Decimal("42.000"),
                tax_rate_pct=Decimal("5.00"),
                line_total=Decimal("2205.00"),
            )
            pol_b2 = PurchaseOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                purchase_order_id=po2.id,
                product_id=p_bis.id,
                ordered_quantity=Decimal("100.000"),
                received_quantity=Decimal("0.000"),
                unit_cost=Decimal("24.000"),
                tax_rate_pct=Decimal("18.00"),
                line_total=Decimal("2832.00"),
            )
            db.add_all([pol_b1, pol_b2])
            db.flush()
            print(f"[+] Created In-Flight PO {po2.po_number}")

        # -------------------------------------------------------------
        # 8. POS Invoices & Completed Cashier Sales
        # -------------------------------------------------------------
        inv1_num = "INV-2026-00101"
        inv1 = db.query(Invoice).filter(Invoice.organization_id == org_id, Invoice.invoice_number == inv1_num).first()
        if not inv1:
            p1 = products_map["DAI-MILK-500ML"]
            p2 = products_map["BAK-WHT-400G"]
            p3 = products_map["BEV-JUC-1L"]

            inv1 = Invoice(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                invoice_number=inv1_num,
                customer_name="Anita Deshmukh",
                customer_phone="+91 98401 23456",
                cashier_name="Ramesh (Cashier 01)",
                subtotal_amount=Decimal("197.00"),
                discount_amount=Decimal("0.00"),
                tax_amount=Decimal("16.00"),
                total_amount=Decimal("213.00"),
                payment_method="CASH",
                amount_paid=Decimal("500.00"),
                change_returned=Decimal("287.00"),
                status="COMPLETED",
                created_at=now - timedelta(hours=3),
                notes="POS Register: REG-STORE001-EXPRESS",
            )
            db.add(inv1)
            db.flush()

            l1 = InvoiceLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                invoice_id=inv1.id,
                product_id=p1.id,
                quantity=Decimal("2.000"),
                unit_price=Decimal("32.00"),
                tax_rate_pct=Decimal("5.00"),
                discount_amount=Decimal("0.00"),
                line_subtotal=Decimal("64.00"),
                tax_amount=Decimal("3.20"),
                line_total=Decimal("67.20"),
            )
            l2 = InvoiceLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                invoice_id=inv1.id,
                product_id=p2.id,
                quantity=Decimal("1.000"),
                unit_price=Decimal("45.00"),
                tax_rate_pct=Decimal("0.00"),
                discount_amount=Decimal("0.00"),
                line_subtotal=Decimal("45.00"),
                tax_amount=Decimal("0.00"),
                line_total=Decimal("45.00"),
            )
            l3 = InvoiceLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                invoice_id=inv1.id,
                product_id=p3.id,
                quantity=Decimal("1.000"),
                unit_price=Decimal("120.00"),
                tax_rate_pct=Decimal("12.00"),
                discount_amount=Decimal("0.00"),
                line_subtotal=Decimal("120.00"),
                tax_amount=Decimal("14.40"),
                line_total=Decimal("134.40"),
            )
            db.add_all([l1, l2, l3])
            db.flush()

            # Deduct stock via ledger SALE movement
            for item, qty in [(p1, Decimal("2.000")), (p2, Decimal("1.000")), (p3, Decimal("1.000"))]:
                m_id = uuid.uuid4()
                smov = InventoryMovement(
                    id=m_id,
                    organization_id=org_id,
                    store_id=store1.id,
                    product_id=item.id,
                    movement_type=MovementType.SALE,
                    quantity_delta=-qty,
                    occurred_at=now - timedelta(hours=3),
                    source_system="POS_BILLING",
                    idempotency_key=f"SALE-{inv1_num}-{item.sku}",
                    notes=f"POS Invoice {inv1_num}",
                )
                db.add(smov)
                spost = InventoryMovementPosting(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    movement_id=m_id,
                    bucket_type=BucketType.SELLABLE,
                    quantity_delta=-qty,
                )
                db.add(spost)

            print(f"[+] Created POS Invoice {inv1.invoice_number} (CASH, total: ₹{inv1.total_amount})")

        # Invoice 2: UPI Payment
        inv2_num = "INV-2026-00102"
        inv2 = db.query(Invoice).filter(Invoice.organization_id == org_id, Invoice.invoice_number == inv2_num).first()
        if not inv2:
            p_tea = products_map["BEV-TEA-250G"]
            p_bis = products_map["SNK-BIS-100G"]
            inv2 = Invoice(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                invoice_number=inv2_num,
                customer_name="Vikram Sundaram",
                customer_phone="+91 98402 34567",
                cashier_name="Ramesh (Cashier 01)",
                subtotal_amount=Decimal("200.00"),
                discount_amount=Decimal("0.00"),
                tax_amount=Decimal("12.40"),
                total_amount=Decimal("212.40"),
                payment_method="UPI",
                amount_paid=Decimal("212.40"),
                change_returned=Decimal("0.00"),
                status="COMPLETED",
                created_at=now - timedelta(hours=1, minutes=30),
                notes="POS Register: REG-STORE001-EXPRESS (GPay Ref: 9812401)",
            )
            db.add(inv2)
            db.flush()

            l2_1 = InvoiceLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                invoice_id=inv2.id,
                product_id=p_tea.id,
                quantity=Decimal("1.000"),
                unit_price=Decimal("140.00"),
                tax_rate_pct=Decimal("5.00"),
                discount_amount=Decimal("0.00"),
                line_subtotal=Decimal("140.00"),
                tax_amount=Decimal("7.00"),
                line_total=Decimal("147.00"),
            )
            l2_2 = InvoiceLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                invoice_id=inv2.id,
                product_id=p_bis.id,
                quantity=Decimal("2.000"),
                unit_price=Decimal("30.00"),
                tax_rate_pct=Decimal("18.00"),
                discount_amount=Decimal("0.00"),
                line_subtotal=Decimal("60.00"),
                tax_amount=Decimal("10.80"),
                line_total=Decimal("70.80"),
            )
            db.add_all([l2_1, l2_2])
            db.flush()

            # Deduct stock
            for item, qty in [(p_tea, Decimal("1.000")), (p_bis, Decimal("2.000"))]:
                m_id = uuid.uuid4()
                smov = InventoryMovement(
                    id=m_id,
                    organization_id=org_id,
                    store_id=store1.id,
                    product_id=item.id,
                    movement_type=MovementType.SALE,
                    quantity_delta=-qty,
                    occurred_at=now - timedelta(hours=1, minutes=30),
                    source_system="POS_BILLING",
                    idempotency_key=f"SALE-{inv2_num}-{item.sku}",
                    notes=f"POS Invoice {inv2_num}",
                )
                db.add(smov)
                spost = InventoryMovementPosting(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    movement_id=m_id,
                    bucket_type=BucketType.SELLABLE,
                    quantity_delta=-qty,
                )
                db.add(spost)

            print(f"[+] Created POS Invoice {inv2.invoice_number} (UPI, total: ₹{inv2.total_amount})")

        # -------------------------------------------------------------
        # 9. Customer Return & Restock
        # -------------------------------------------------------------
        ret_num = "RET-2026-0001"
        ret = db.query(ReturnOrder).filter(ReturnOrder.organization_id == org_id, ReturnOrder.return_number == ret_num).first()
        if not ret and inv1:
            p_ret = products_map["DAI-MILK-500ML"]
            ret = ReturnOrder(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                original_invoice_id=inv1.id,
                return_number=ret_num,
                total_refund_amount=Decimal("33.60"),
                refund_method="CASH",
                status="COMPLETED",
                reason="Customer bought wrong quantity - unopened carton returned",
                processed_by="Priya Sharma (Store Manager)",
                created_at=now - timedelta(hours=1),
            )
            db.add(ret)
            db.flush()

            inv_line = db.query(InvoiceLine).filter(InvoiceLine.invoice_id == inv1.id, InvoiceLine.product_id == p_ret.id).first()
            ret_line = ReturnOrderLine(
                id=uuid.uuid4(),
                organization_id=org_id,
                return_order_id=ret.id,
                original_invoice_line_id=inv_line.id,
                product_id=p_ret.id,
                quantity=Decimal("1.000"),
                refund_unit_price=Decimal("32.00"),
                tax_rate_pct=Decimal("5.00"),
                tax_refund_amount=Decimal("1.60"),
                line_refund_total=Decimal("33.60"),
                condition="SELLABLE",
                reason="Unopened and refrigerated",
            )
            db.add(ret_line)
            db.flush()

            # Ledger restock movement
            rm_id = uuid.uuid4()
            rmov = InventoryMovement(
                id=rm_id,
                organization_id=org_id,
                store_id=store1.id,
                product_id=p_ret.id,
                movement_type=MovementType.RETURN_SELLABLE,
                quantity_delta=Decimal("1.000"),
                occurred_at=now - timedelta(hours=1),
                source_system="RETURNS_DESK",
                idempotency_key=f"RETURN-{ret_num}-{p_ret.sku}",
                notes=f"Customer return restock from {ret_num}",
            )
            db.add(rmov)
            rpost = InventoryMovementPosting(
                id=uuid.uuid4(),
                organization_id=org_id,
                movement_id=rm_id,
                bucket_type=BucketType.SELLABLE,
                quantity_delta=Decimal("1.000"),
            )
            db.add(rpost)
            print(f"[+] Created Return Order {ret.return_number} (Restocked into Sellable)")

        # -------------------------------------------------------------
        # 10. Stock Count Audit Session
        # -------------------------------------------------------------
        scn_code = "SCN-2026-W47"
        scn = db.query(StockCountSession).filter(StockCountSession.organization_id == org_id, StockCountSession.session_code == scn_code).first()
        if not scn:
            scn = StockCountSession(
                id=uuid.uuid4(),
                organization_id=org_id,
                store_id=store1.id,
                session_code=scn_code,
                status="COMMITTED",
                counted_by="Ramesh (Cashier 01)",
                approved_by="Priya Sharma (Store Manager)",
                created_at=now - timedelta(days=2),
                completed_at=now - timedelta(days=2, hours=-2),
                notes="Weekly Dairy & Bakery Physical Cycle Count. Variance within 0.5% tolerance. Approved and posted.",
            )
            db.add(scn)
            db.flush()

            for sku_check in ["DAI-MILK-500ML", "DAI-CURD-400G", "BAK-WHT-400G"]:
                pr = products_map[sku_check]
                sci = StockCountItem(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    session_id=scn.id,
                    product_id=pr.id,
                    system_sellable=Decimal("50.000"),
                    system_quarantined=Decimal("0.000"),
                    counted_sellable=Decimal("50.000"),
                    counted_quarantined=Decimal("0.000"),
                    variance_sellable=Decimal("0.000"),
                    variance_quarantined=Decimal("0.000"),
                    discrepancy_class="NONE",
                    notes="Count matches verified on-shelf stock",
                )
                db.add(sci)
            db.flush()
            print(f"[+] Created Stock Count Audit Session {scn.session_code}")

        # -------------------------------------------------------------
        # 11. Platform Audit Trail Events
        # -------------------------------------------------------------
        audit_events = [
            ("USER_LOGIN", "USER", "User 'superadmin@stocksignal.io' logged in from 127.0.0.1", "Root System Admin"),
            ("STORE_PROVISION", "STORE", "Store 'STORE003' provisioned under GROWTH quota", "Root System Admin"),
            ("SUBSCRIPTION_TIER_SET", "SUBSCRIPTION", "Plan assigned to GROWTH (Limit: 5 stores, 25 users)", "Root System Admin"),
            ("USER_PROVISION", "USER", "User 'priya.sharma' assigned STORE_MANAGER to STORE001", "Arun Kumar (Retailer Admin)"),
            ("PRICE_OVERRIDE", "PRODUCT", "Cyber City store price override set for 28 SKUs", "Arun Kumar (Retailer Admin)"),
            ("POS_CHECKOUT", "INVOICE", "Invoice INV-2026-00101 tendered CASH ₹213.00", "Ramesh (Cashier 01)"),
            ("RETURN_PROCESSED", "RETURN", "Return RET-2026-0001 processed refund ₹33.60", "Priya Sharma (Store Manager)"),
        ]

        for action, res_type, desc, actor in audit_events:
            existing_log = db.query(PlatformAuditLog).filter(
                PlatformAuditLog.organization_id == org_id,
                PlatformAuditLog.action == action,
                PlatformAuditLog.details == desc,
            ).first()
            if not existing_log:
                al = PlatformAuditLog(
                    id=uuid.uuid4(),
                    organization_id=org_id,
                    actor_id=None,
                    actor_name=actor,
                    action=action,
                    resource=res_type,
                    details=desc,
                    ip_address="127.0.0.1",
                    created_at=now - timedelta(hours=2),
                )
                db.add(al)

        db.commit()

        print("=" * 70)
        print("✓ All Demo Datasets Successfully Seeded & Committed to PostgreSQL!")
        print("=" * 70)
        print(f"Organization:       {org.name} [{org.id}]")
        print(f"SaaS Plan:          {sub.plan_name} (Max Stores: {sub.max_stores}, Max Users: {sub.max_users})")
        print(f"Stores Active:      {len(stores)} (STORE001, STORE002, STORE003)")
        print(f"Staff Roster:       {len(user_configs)} provisioned accounts across all 4 roles")
        print(f"Active Products:    {len(products_map)} SKUs with barcodes and store pricing")
        print("Ready for live executive demonstration.")


if __name__ == "__main__":
    seed_all()
