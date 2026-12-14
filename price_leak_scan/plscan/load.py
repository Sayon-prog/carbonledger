"""Read CSV/Excel exports and turn them into canonical tables."""
from pathlib import Path
import re

import pandas as pd

from .schema import OBSERVATION_FIELDS, PRICE_LIST_FIELDS, SELLER_FIELDS, build_mapping

REQUIRED_OBS = ["date", "platform", "sku_id", "selling_price"]


def read_table(path):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        return pd.read_excel(path)
    return pd.read_csv(path)


def _to_number(s):
    return pd.to_numeric(
        s.astype(str).str.replace(r"[₹,\s]|Rs\.?|INR", "", regex=True).replace({"": None, "nan": None, "-": None}),
        errors="coerce",
    )


def _to_date(s):
    """Parse one file's dates. ISO (2026-12-01) is read as such; otherwise day comes first, as in Indian exports."""
    txt = s.astype(str).str.strip()
    iso = txt.str.match(r"^\d{4}-\d{2}-\d{2}")
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    if iso.any():
        out[iso] = pd.to_datetime(txt[iso].str[:10], format="%Y-%m-%d", errors="coerce")
    if (~iso).any():
        out[~iso] = pd.to_datetime(txt[~iso], dayfirst=True, errors="coerce", format="mixed")
    return out.dt.normalize()


def _to_bool_stock(s):
    v = s.astype(str).str.strip().str.lower()
    yes = {"1", "true", "yes", "y", "in stock", "instock", "available"}
    no = {"0", "false", "no", "n", "out of stock", "oos", "unavailable", "sold out"}
    return v.map(lambda x: True if x in yes else (False if x in no else None))


def parse_pack_grams(text):
    """Pull a size in grams or ml from text like '200 g', '1 kg', '500ml', '2 x 100 g'."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None, 1
    t = str(text).lower().replace(",", "")
    count = 1
    m = re.search(r"(\d+)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|grams?|l|ltr|litres?|ml)", t)
    if m:
        count = int(m.group(1))
        qty, unit = float(m.group(2)), m.group(3)
    else:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|grams?|l|ltr|litres?|ml)\b", t)
        if not m:
            return None, count
        qty, unit = float(m.group(1)), m.group(2)
    mult = 1000 if unit in ("kg", "l", "ltr", "litre", "litres") else 1
    return qty * mult * count, count


def load_observations(paths, platform=None):
    frames = []
    for p in paths:
        raw = read_table(p)
        mapping = build_mapping(raw.columns, OBSERVATION_FIELDS)
        df = raw.rename(columns=mapping)[list(mapping.values())].copy()
        if "platform" not in df.columns:
            df["platform"] = platform or Path(p).stem.split("_")[0]
        df["source_file"] = Path(p).name
        if "date" in df.columns:  # parse per file: exports use different date formats
            df["date"] = _to_date(df["date"])
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    missing = [c for c in REQUIRED_OBS if c not in df.columns]
    if missing:
        raise ValueError(f"Observation files are missing required columns: {missing}")

    df["platform"] = df["platform"].astype(str).str.strip().str.title()
    df["sku_id"] = df["sku_id"].astype(str).str.strip()
    for c in ("mrp", "selling_price", "member_price", "units_sold", "sales_value", "availability_pct", "pack_count"):
        if c in df.columns:
            df[c] = _to_number(df[c])
    if "in_stock" in df.columns:
        df["in_stock"] = _to_bool_stock(df["in_stock"])
    elif "availability_pct" in df.columns:
        df["in_stock"] = df["availability_pct"] > 0
    if "city" in df.columns:
        df["city"] = df["city"].fillna("All").astype(str).str.strip().str.title()
    else:
        df["city"] = "All"

    size_src = df["pack_size"] if "pack_size" in df.columns else df.get("sku_name")
    if size_src is not None:
        parsed = size_src.map(parse_pack_grams)
        df["size_g"] = parsed.map(lambda t: t[0])
        if "pack_count" not in df.columns:
            df["pack_count"] = parsed.map(lambda t: t[1])
    df = df.dropna(subset=["date", "selling_price"])
    return df


def load_price_list(path):
    raw = read_table(path)
    mapping = build_mapping(raw.columns, PRICE_LIST_FIELDS)
    df = raw.rename(columns=mapping)[list(mapping.values())].copy()
    if "sku_id" not in df.columns:
        raise ValueError("Price list needs a SKU id column")
    if not {"distributor_landing_price", "retailer_landing_price"} & set(df.columns):
        raise ValueError("Price list needs a distributor or retailer landing price column")
    df["sku_id"] = df["sku_id"].astype(str).str.strip()
    for c in ("mrp", "distributor_landing_price", "retailer_landing_price"):
        if c in df.columns:
            df[c] = _to_number(df[c])
    return df


def load_sellers(path):
    raw = read_table(path)
    mapping = build_mapping(raw.columns, SELLER_FIELDS)
    df = raw.rename(columns=mapping)[list(mapping.values())].copy()
    df["seller_key"] = df["seller"].astype(str).str.strip().str.lower()
    return df
