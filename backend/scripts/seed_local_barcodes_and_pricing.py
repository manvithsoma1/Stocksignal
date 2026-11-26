"""
Seed realistic primary barcodes, base pricing, and tax rates for existing products
in the local StockSignal PostgreSQL database.
"""
import uuid
from decimal import Decimal
from sqlalchemy import text
from app.db.session import engine

PRICE_MAP = {
    "DAI-MILK-500ML": {"purchase": "28.000", "selling": "32.000", "tax": "5.00", "brand": "Amul", "barcode": "8901262010015"},
    "DAI-CURD-400G": {"purchase": "32.000", "selling": "38.000", "tax": "5.00", "brand": "Nandini", "barcode": "8901262010022"},
    "DAI-PAN-200G": {"purchase": "85.000", "selling": "105.000", "tax": "5.00", "brand": "Milky Mist", "barcode": "8901262010039"},
    "DAI-BUT-100G": {"purchase": "48.000", "selling": "56.000", "tax": "12.00", "brand": "Amul", "barcode": "8901262010046"},
    "BAK-WHT-400G": {"purchase": "35.000", "selling": "45.000", "tax": "0.00", "brand": "Modern", "barcode": "8901262010053"},
    "BEV-JUC-1L": {"purchase": "90.000", "selling": "120.000", "tax": "12.00", "brand": "Real", "barcode": "8901262010060"},
    "BEV-TEA-250G": {"purchase": "110.000", "selling": "140.000", "tax": "5.00", "brand": "Tata Tea", "barcode": "8901262010077"},
    "SNK-BIS-100G": {"purchase": "22.000", "selling": "30.000", "tax": "18.00", "brand": "Britannia", "barcode": "8901262010084"},
    "PC-SOAP-125G": {"purchase": "38.000", "selling": "50.000", "tax": "18.00", "brand": "Dettol", "barcode": "8901262010091"},
    "HH-DET-1KG": {"purchase": "130.000", "selling": "170.000", "tax": "18.00", "brand": "Surf Excel", "barcode": "8901262010107"},
    "HH-CLN-500ML": {"purchase": "85.000", "selling": "115.000", "tax": "18.00", "brand": "Lizol", "barcode": "8901262010114"},
}

def seed():
    with engine.connect() as conn:
        with conn.begin():
            # 1. Fetch all products
            products = conn.execute(
                text("SELECT id, organization_id, sku, name, brand FROM products ORDER BY sku")
            ).fetchall()

            # 2. Fetch all stores
            stores = conn.execute(
                text("SELECT id, organization_id, store_code FROM stores")
            ).fetchall()

            barcode_counter = 8901262010120
            updated_prods = 0
            inserted_barcodes = 0
            mapped_store_products = 0

            for p in products:
                pid, org_id, sku, name, current_brand = p[0], p[1], p[2], p[3], p[4]
                info = PRICE_MAP.get(sku, None)

                if info:
                    purchase = Decimal(info["purchase"])
                    selling = Decimal(info["selling"])
                    tax = Decimal(info["tax"])
                    brand = info["brand"]
                    bc = info["barcode"]
                else:
                    purchase = Decimal("50.000")
                    selling = Decimal("75.000")
                    tax = Decimal("18.00")
                    brand = current_brand or "StockSignal Retail"
                    bc = str(barcode_counter)
                    barcode_counter += 7

                # Update product base fields
                conn.execute(
                    text("""
                        UPDATE products
                        SET base_purchase_price = :purchase,
                            base_selling_price = :selling,
                            tax_rate_pct = :tax,
                            brand = COALESCE(brand, :brand),
                            status = 'ACTIVE'
                        WHERE id = :pid
                    """),
                    {"purchase": purchase, "selling": selling, "tax": tax, "brand": brand, "pid": pid}
                )
                updated_prods += 1

                # Check if barcode exists
                existing_bc = conn.execute(
                    text("SELECT id FROM product_barcodes WHERE organization_id = :org_id AND barcode = :bc"),
                    {"org_id": org_id, "bc": bc}
                ).fetchone()

                if not existing_bc:
                    conn.execute(
                        text("""
                            INSERT INTO product_barcodes (id, organization_id, product_id, barcode, barcode_type, is_primary, is_active)
                            VALUES (:id, :org_id, :pid, :bc, 'EAN13', true, true)
                        """),
                        {"id": uuid.uuid4(), "org_id": org_id, "pid": pid, "bc": bc}
                    )
                    inserted_barcodes += 1

                # Ensure product is mapped to all stores
                for st in stores:
                    st_id, st_org = st[0], st[1]
                    if st_org == org_id:
                        sp_exists = conn.execute(
                            text("SELECT id FROM store_products WHERE store_id = :st_id AND product_id = :pid"),
                            {"st_id": st_id, "pid": pid}
                        ).fetchone()

                        if not sp_exists:
                            conn.execute(
                                text("""
                                    INSERT INTO store_products (id, organization_id, store_id, product_id, is_active)
                                    VALUES (:id, :org_id, :st_id, :pid, true)
                                """),
                                {"id": uuid.uuid4(), "org_id": org_id, "st_id": st_id, "pid": pid}
                            )
                            mapped_store_products += 1

            print(f"Successfully seeded: {updated_prods} products updated, {inserted_barcodes} barcodes added, {mapped_store_products} store mappings created.")

if __name__ == "__main__":
    seed()

