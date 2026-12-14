# Price Leak Scan

Finds channel price leaks for an FMCG brand using **the brand's own exports**: its quick-commerce and marketplace portal reports plus its trade price list. Nothing is scraped; every platform we checked (Amazon.in, Flipkart, Blinkit, Zepto, BigBasket, JioMart) bars automated price collection in its terms.

## What it checks

| Check | Question | Needs |
| --- | --- | --- |
| H1 | Do SKUs sell below the retailer's landing price for 3+ days running? | Platform prices + brand price list |
| H2 | Does the same SKU sell at very different prices across cities and platforms? | Platform prices by city |
| H3 | Are sellers the brand hasn't authorised selling, and undercutting? | Seller column (Amazon/Flipkart) + authorised seller list |
| H4 | Does the brand discount deeper than peers? | Peer-brand rows (category or vendor reports) |
| H5 | Are combos cheaper per gram than singles? | Pack sizes |
| H6 | Where does stock run out? | Stock status or availability % |

Thresholds live in `plscan/checks.py` (`THRESHOLDS`) and match the hypothesis doc. Fewer than 30 observations is reported as "Unclear".

## What to ask the brand for

1. **Platform exports, last 4 to 8 weeks**, as Excel or CSV:
   - Blinkit Seller Hub: Performance > Sales Performance > Download report (order-level, with customer city); Pricing bulk download (MRP, selling price); Product Expansion detailed report (store availability %).
   - Zepto, Instamart, BigBasket and JioMart brand or vendor portals: the equivalent sales, price and availability reports.
   - Amazon Seller or Vendor Central sales reports, and any digital-shelf vendor file the brand already licenses (price by pincode, Buy Box seller).
2. **Trade price list**: SKU code, MRP, price to distributor (PTD) and price to retailer (PTR), by state if they differ.
3. **Authorised online sellers and distributors** (names as they appear on Amazon and Flipkart).

Column names don't need to match: `plscan/schema.py` maps common portal headers (for example "Item Id", "Customer City", "PTR", "Sold By"). Add an alias there when a new export uses a header it doesn't know.

## Run it

```bash
pip install pandas openpyxl
python run.py --obs blinkit.xlsx zepto.csv amazon.csv --price-list price_list.xlsx \
              --sellers authorised_sellers.csv --brand "Brand name" --out out/
```

Output: `out/scan.md` (scorecard and top rows per check) and one `hN_detail.csv` per check.

## Sample data

`sample/` holds **synthetic** exports for a fictional brand, "Sunrise Snacks", with planted leaks (see `sample/make_sample.py`). They are not real prices. Tests in `tests/` check the engine finds each planted leak:

```bash
python -m pytest -q tests
```

## Limits

- A finding is consistent with a leak, not proof of one; platform-funded discounts look the same as brand-funded ones. The paid audit uses DMS and claims data to prove the cause.
- Price lists by state are collapsed to the lowest price per SKU for now.
- On Blinkit's seller model the brand sets its own selling price, so a low price there may be the brand's own choice. Ask which model each SKU runs on.
