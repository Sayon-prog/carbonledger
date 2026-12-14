"""Canonical fields and the column-name aliases seen in brand portal exports.

Portal exports differ in naming (Blinkit Seller Hub, Zepto and Instamart brand
portals, Amazon Seller/Vendor Central, digital-shelf vendor files). We map any
header to a canonical name by normalising it and looking it up here. Add new
aliases as real exports arrive; never rename the canonical keys.
"""
import re

# Platform observation file: one row = one SKU, platform, location, date.
OBSERVATION_FIELDS = {
    "date": ["date", "order date", "observation date", "snapshot date", "day", "report date"],
    "platform": ["platform", "channel", "marketplace", "retailer"],
    "city": ["city", "customer city", "supply city", "cluster", "region"],
    "pincode": ["pincode", "pin code", "postcode", "zip", "pin"],
    "store_id": ["store id", "dark store", "darkstore", "store", "outlet id"],
    "brand": ["brand", "brand name"],
    "sku_id": ["sku id", "sku", "item id", "product id", "pid", "asin", "fsn", "upc", "ean", "material code"],
    "sku_name": ["sku name", "product name", "item name", "title", "product title", "product"],
    "pack_size": ["pack size", "grammage", "net quantity", "size", "variant description", "uom", "variant"],
    "pack_count": ["pack count", "units per pack", "multipack", "combo count", "pack of"],
    "mrp": ["mrp", "max retail price", "maximum retail price", "list price"],
    "selling_price": ["selling price", "sp", "price", "offer price", "sale price", "our price", "deal price", "asp"],
    "member_price": ["member price", "prime price", "plus price", "pass price"],
    "in_stock": ["in stock", "instock", "available", "availability flag", "stock status", "oos"],
    "availability_pct": ["availability %", "availability (%)", "availability", "availability pct", "% availability"],
    "seller": ["seller", "seller name", "sold by", "buy box seller", "merchant"],
    "units_sold": ["units sold", "units", "quantity", "qty", "sales (units)", "ordered units"],
    "sales_value": ["sales value", "sales (inr)", "gmv", "revenue", "ordered revenue", "sales"],
}

# Brand price list (from the client): the real trade prices we could never see publicly.
PRICE_LIST_FIELDS = {
    "sku_id": OBSERVATION_FIELDS["sku_id"],
    "sku_name": OBSERVATION_FIELDS["sku_name"],
    "state": ["state", "region", "zone"],
    "mrp": OBSERVATION_FIELDS["mrp"],
    "distributor_landing_price": ["distributor landing price", "dlp", "distributor price", "db landing", "dist price", "ptd", "price to distributor"],
    "retailer_landing_price": ["retailer landing price", "rlp", "retailer price", "ptr", "price to retailer", "trade price"],
}

# Authorised seller list (from the client).
SELLER_FIELDS = {
    "seller": OBSERVATION_FIELDS["seller"] + ["authorised seller", "distributor name"],
    "platform": OBSERVATION_FIELDS["platform"],
}


def normalise(header: str) -> str:
    h = str(header).strip().lower()
    h = re.sub(r"[_\-\.]+", " ", h)
    h = re.sub(r"\s+", " ", h)
    return h


def build_mapping(headers, fields):
    """Return {original_header: canonical_name} for headers we recognise.

    Exact alias matches win; the first header to claim a canonical name keeps it.
    """
    lookup = {}
    for canon, aliases in fields.items():
        lookup.setdefault(normalise(canon), canon)
        for a in aliases:
            lookup.setdefault(normalise(a), canon)
    mapping, taken = {}, set()
    for h in headers:
        canon = lookup.get(normalise(h))
        if canon and canon not in taken:
            mapping[h] = canon
            taken.add(canon)
    return mapping
