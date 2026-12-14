"""Generate synthetic exports with known, planted leaks. Not real data.

Planted on purpose so tests can check the engine finds them:
- H1: SKU SS-CHIPS-52 on Zepto in Mumbai sells below retailer landing for 5 days running.
- H2: SKU SS-NAMKEEN-200 is ~15% cheaper in Lucknow than elsewhere.
- H3: an unknown Amazon seller "QuickDeals Traders" undercuts the brand store.
- H5: the 3x combo of SS-CHIPS-52 is cheaper per gram than the single.
- H6: SS-RINGS-30 is out of stock on Blinkit in Bengaluru half the time.
"""
import random
from pathlib import Path

import pandas as pd

random.seed(7)
OUT = Path(__file__).resolve().parent
DAYS = pd.date_range("2026-12-01", periods=7)
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Lucknow"]
SKUS = [  # id, name, size, mrp, rlp, dlp
    ("SS-CHIPS-52", "Sunrise Snacks Classic Salted Chips 52 g", "52 g", 20, 17.0, 16.0),
    ("SS-CHIPS-52-X3", "Sunrise Snacks Classic Salted Chips Combo (3 x 52 g)", "3 x 52 g", 60, 51.0, 48.0),
    ("SS-NAMKEEN-200", "Sunrise Snacks Bhujia 200 g", "200 g", 55, 47.0, 44.0),
    ("SS-RINGS-30", "Sunrise Snacks Rings 30 g", "30 g", 10, 8.5, 8.0),
    ("SS-PUFFS-60", "Sunrise Snacks Puffs 60 g", "60 g", 20, 17.0, 16.0),
]


def price(sku, mrp, platform, city, day_i):
    p = mrp * random.uniform(0.9, 0.98)
    if sku == "SS-CHIPS-52" and platform == "Zepto" and city == "Mumbai" and 1 <= day_i <= 5:
        p = 15.0
    if sku == "SS-NAMKEEN-200" and city == "Lucknow":
        p = mrp * 0.80
    if sku == "SS-CHIPS-52-X3":
        p = 44.0
    return round(p, 1)


def main():
    qc = []
    for platform in ("Blinkit", "Zepto"):
        for d_i, d in enumerate(DAYS):
            for city in CITIES:
                for sku, name, size, mrp, *_ in SKUS:
                    oos = sku == "SS-RINGS-30" and platform == "Blinkit" and city == "Bengaluru" and d_i % 2 == 0
                    qc.append({"Order Date": d.strftime("%d-%m-%Y"), "Customer City": city, "Item Id": sku,
                               "Product Name": name, "Variant Description": size, "MRP": mrp,
                               "Selling Price": price(sku, mrp, platform, city, d_i),
                               "Stock Status": "Out of Stock" if oos else "In Stock",
                               "Units Sold": 0 if oos else random.randint(20, 120), "platform": platform})
    pd.DataFrame(qc).to_csv(OUT / "quickcommerce_export.csv", index=False)

    amz = []
    for d in DAYS:
        for sku, name, size, mrp, *_ in SKUS:
            amz.append({"Date": d.date(), "ASIN": sku, "Title": name, "Size": size, "List Price": mrp,
                        "Price": round(mrp * 0.95, 1), "Sold By": "Sunrise Snacks Official", "Units": 30})
            if sku == "SS-NAMKEEN-200":
                amz.append({"Date": d.date(), "ASIN": sku, "Title": name, "Size": size, "List Price": mrp,
                            "Price": 41.0, "Sold By": "QuickDeals Traders", "Units": 12})
    pd.DataFrame(amz).assign(Marketplace="Amazon").to_csv(OUT / "amazon_export.csv", index=False)

    pd.DataFrame([{"Material Code": s[0], "Product Name": s[1], "MRP": s[3], "PTR": s[4], "PTD": s[5]} for s in SKUS]
                 ).to_csv(OUT / "price_list.csv", index=False)
    pd.DataFrame([{"Seller Name": "Sunrise Snacks Official", "Platform": "Amazon"}]).to_csv(OUT / "authorised_sellers.csv", index=False)
    print("Sample files written to", OUT)


if __name__ == "__main__":
    main()
