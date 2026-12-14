"""Hypothesis checks H1-H6. Thresholds match the hypothesis doc; change them there first."""
import re
from dataclasses import dataclass, field

import pandas as pd

THRESHOLDS = {
    "min_obs": 30,                 # nothing is reported on fewer observations
    "h1_share_below": 0.30,        # share of observations below retailer landing
    "h1_run_days": 3,              # consecutive days below retailer landing
    "h1_sku_share": 0.60,          # share of SKUs flagged to confirm (3 of 5)
    "h2_spread_flag": 0.10,        # (max-min)/median across cities and platforms
    "h2_spread_kill": 0.05,
    "h3_sellers_per_sku": 3,
    "h4_ratio": 1.5,               # brand discount depth vs peer median
    "h5_gap": 0.10,                # combo per-gram price below single
    "h6_oos_share": 0.20,
}


@dataclass
class Result:
    code: str
    title: str
    status: str            # confirmed | killed | unclear | no data
    summary: str
    table: pd.DataFrame = field(default_factory=pd.DataFrame)
    rupees: float = None   # estimated leak in INR when units are known


def _longest_run(dates):
    """Longest run of consecutive calendar days in a sorted series of dates."""
    days = sorted(set(pd.to_datetime(dates)))
    best = run = 0
    prev = None
    for d in days:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


def _brand_only(obs, brand):
    if brand and "brand" in obs.columns:
        mask = obs["brand"].astype(str).str.lower() == brand.lower()
        if mask.any():
            return obs[mask]
    return obs


def h1_below_trade_price(obs, price_list, brand=None, t=THRESHOLDS):
    title = "Selling below the retailer's landing price"
    if price_list is None:
        return Result("H1", title, "no data", "Needs the brand's price list (retailer and distributor landing price per SKU).")
    o = _brand_only(obs, brand)
    pl = price_list.groupby("sku_id", as_index=False).agg(
        {c: "min" for c in ("retailer_landing_price", "distributor_landing_price") if c in price_list.columns})
    m = o.merge(pl, on="sku_id", how="inner")
    if "in_stock" in m.columns:
        m = m[m["in_stock"] != False]  # noqa: E712  stale prices on sold-out listings
    if len(m) < t["min_obs"]:
        return Result("H1", title, "unclear", f"Only {len(m)} observations matched the price list; need {t['min_obs']}.")
    ref = m["retailer_landing_price"] if "retailer_landing_price" in m.columns else m["distributor_landing_price"]
    m["below_rlp"] = m["selling_price"] < ref
    m["gap_rs"] = (ref - m["selling_price"]).clip(lower=0)
    if "distributor_landing_price" in m.columns:
        m["below_dlp"] = m["selling_price"] < m["distributor_landing_price"]
    rows = []
    for (sku, plat, city), g in m.groupby(["sku_id", "platform", "city"]):
        below = g[g["below_rlp"]]
        rows.append({
            "sku_id": sku,
            "sku_name": g["sku_name"].iloc[0] if "sku_name" in g else "",
            "platform": plat, "city": city,
            "observations": len(g),
            "share_below_rlp": round(g["below_rlp"].mean(), 2),
            "share_below_dlp": round(g["below_dlp"].mean(), 2) if "below_dlp" in g else None,
            "longest_run_days": _longest_run(below["date"]) if len(below) else 0,
            "lowest_price": g["selling_price"].min(),
            "retailer_landing": ref.loc[g.index].min(),
            "leak_rs": float((below["gap_rs"] * below["units_sold"]).sum()) if "units_sold" in g else None,
        })
    tab = pd.DataFrame(rows)
    tab["flag"] = (tab["share_below_rlp"] >= t["h1_share_below"]) & (tab["longest_run_days"] >= t["h1_run_days"])
    tab = tab.sort_values(["flag", "share_below_rlp"], ascending=False)
    skus = tab["sku_id"].nunique()
    flagged = tab.loc[tab["flag"], "sku_id"].nunique()
    rupees = tab["leak_rs"].sum() if tab["leak_rs"].notna().any() else None
    share = flagged / skus if skus else 0
    if share >= t["h1_sku_share"]:
        status = "confirmed"
    elif flagged == 0 and (tab["longest_run_days"] < t["h1_run_days"]).all():
        status = "killed"
    else:
        status = "unclear"
    summary = (f"{flagged} of {skus} SKUs sold below retailer landing price on {int(t['h1_share_below']*100)}%+ of "
               f"observations for {t['h1_run_days']}+ days running somewhere.")
    if rupees:
        summary += f" Estimated gap on units sold: Rs {rupees:,.0f}."
    return Result("H1", title, status, summary, tab, rupees)


def h2_price_spread(obs, brand=None, t=THRESHOLDS):
    title = "Same SKU, very different prices across cities and platforms"
    o = _brand_only(obs, brand)
    if "in_stock" in o.columns:
        o = o[o["in_stock"] != False]  # noqa: E712
    if len(o) < t["min_obs"]:
        return Result("H2", title, "unclear", f"Only {len(o)} observations; need {t['min_obs']}.")
    daily = o.groupby(["sku_id", "date"]).agg(
        lo=("selling_price", "min"), hi=("selling_price", "max"), med=("selling_price", "median"),
        locations=("selling_price", "size"))
    daily = daily[daily["locations"] >= 2]
    if daily.empty:
        return Result("H2", title, "no data", "Each SKU was seen in only one city or platform per day.")
    daily["spread"] = (daily["hi"] - daily["lo"]) / daily["med"]
    per = daily.groupby(level="sku_id").agg(median_spread=("spread", "median"), max_spread=("spread", "max"),
                                            days=("spread", "size")).reset_index()
    names = o.groupby("sku_id")["sku_name"].first() if "sku_name" in o else None
    if names is not None:
        per["sku_name"] = per["sku_id"].map(names)
    per["flag"] = per["median_spread"] > t["h2_spread_flag"]
    per = per.sort_values("median_spread", ascending=False)
    flagged = int(per["flag"].sum())
    if flagged >= len(per) / 2:
        status = "confirmed"
    elif (per["median_spread"] < t["h2_spread_kill"]).mean() > 0.5:
        status = "killed"
    else:
        status = "unclear"
    per["median_spread"] = per["median_spread"].round(3)
    per["max_spread"] = per["max_spread"].round(3)
    return Result("H2", title, status,
                  f"{flagged} of {len(per)} SKUs have a typical daily spread above {int(t['h2_spread_flag']*100)}%.", per)


def h3_unknown_sellers(obs, sellers=None, brand=None, t=THRESHOLDS):
    title = "Sellers the brand hasn't authorised"
    o = _brand_only(obs, brand)
    if "seller" not in o.columns or o["seller"].isna().all():
        return Result("H3", title, "no data", "No seller column in the exports (Amazon and Flipkart only).")
    o = o.dropna(subset=["seller"]).copy()
    o["seller_key"] = o["seller"].astype(str).str.strip().str.lower()
    per_sku = o.groupby("sku_id")["seller_key"].nunique()
    if sellers is not None:
        known = set(sellers["seller_key"])
        o["authorised"] = o["seller_key"].isin(known)
    else:
        o["authorised"] = None
    tab = o.groupby(["platform", "seller"]).agg(
        skus=("sku_id", "nunique"), observations=("sku_id", "size"),
        lowest_price=("selling_price", "min"), authorised=("authorised", "first")).reset_index()
    tab = tab.sort_values(["authorised", "observations"], ascending=[True, False])
    avg = per_sku.mean()
    unknown = int((tab["authorised"] == False).sum()) if sellers is not None else None  # noqa: E712
    if sellers is None:
        status = "unclear"
        summary = (f"{tab['seller'].nunique()} distinct sellers, {avg:.1f} per SKU on average. "
                   "Needs the brand's authorised seller list to tell which are unknown.")
    else:
        # Undercutting: an unknown seller priced below the lowest authorised price for the same SKU.
        auth_min = o[o["authorised"]].groupby("sku_id")["selling_price"].min()
        rogue = o[~o["authorised"]].copy()
        rogue["auth_min"] = rogue["sku_id"].map(auth_min)
        undercut = int(rogue.loc[rogue["selling_price"] < rogue["auth_min"], "seller_key"].nunique())
        if unknown == 0:
            status = "killed"
        elif undercut or avg >= t["h3_sellers_per_sku"]:
            status = "confirmed"
        else:
            status = "unclear"
        summary = (f"{unknown} seller(s) not on the authorised list, {undercut} of them undercutting authorised "
                   f"sellers; {avg:.1f} sellers per SKU on average.")
    return Result("H3", title, status, summary, tab)


def h4_discount_vs_peers(obs, brand=None, t=THRESHOLDS):
    title = "Deeper discounting than category peers"
    if not brand or "brand" not in obs.columns or "mrp" not in obs.columns:
        return Result("H4", title, "no data", "Needs peer-brand rows and MRP in the same export (vendor or category reports).")
    o = obs.dropna(subset=["mrp"]).copy()
    o = o[o["mrp"] > 0]
    o["discount"] = 1 - o["selling_price"] / o["mrp"]
    by = o.groupby("brand").agg(mean_discount=("discount", "mean"), share_on_deal=("discount", lambda s: (s > 0.05).mean()),
                                observations=("discount", "size")).reset_index()
    mine = by[by["brand"].str.lower() == brand.lower()]
    peers = by[by["brand"].str.lower() != brand.lower()]
    if mine.empty or peers.empty:
        return Result("H4", title, "no data", "No peer brands in the export.", by)
    ratio = mine["mean_discount"].iloc[0] / max(peers["mean_discount"].median(), 1e-9)
    status = "confirmed" if ratio >= t["h4_ratio"] else ("killed" if ratio <= 1.1 else "unclear")
    by["mean_discount"] = by["mean_discount"].round(3)
    by["share_on_deal"] = by["share_on_deal"].round(2)
    return Result("H4", title, status, f"{brand} discounts {ratio:.1f}x the peer median.", by)


_SIZE_RE = re.compile(r"(\d+\s*[x×*]\s*)?\d+(\.\d+)?\s*(kg|g|gm|gms|grams?|l|ltr|litres?|ml)\b|pack of \d+|combo|\(.*?\)", re.I)


def _family(name):
    return re.sub(r"\s+", " ", _SIZE_RE.sub("", str(name).lower())).strip(" -,")


def h5_pack_ladder(obs, brand=None, t=THRESHOLDS):
    title = "Combos cheaper per gram than singles"
    o = _brand_only(obs, brand)
    if "size_g" not in o.columns or o["size_g"].isna().all() or "sku_name" not in o.columns:
        return Result("H5", title, "no data", "No pack sizes to compare.")
    o = o.dropna(subset=["size_g"]).copy()
    o["family"] = o["sku_name"].map(_family)
    o["per_g"] = o["selling_price"] / o["size_g"]
    o["single_g"] = o["size_g"] / o["pack_count"].fillna(1).clip(lower=1)
    rows = []
    for (fam, plat, unit), g in o.groupby(["family", "platform", "single_g"]):
        singles = g[g["pack_count"].fillna(1) <= 1]
        combos = g[g["pack_count"].fillna(1) > 1]
        if singles.empty or combos.empty:
            continue
        s, c = singles["per_g"].median(), combos["per_g"].median()
        rows.append({"family": fam, "platform": plat, "single_size_g": unit,
                     "single_per_g": round(s, 4), "combo_per_g": round(c, 4), "gap": round(1 - c / s, 3)})
    tab = pd.DataFrame(rows)
    if tab.empty:
        return Result("H5", title, "no data", "No single and combo of the same product on the same platform.")
    tab["flag"] = tab["gap"] >= t["h5_gap"]
    tab = tab.sort_values("gap", ascending=False)
    n = int(tab["flag"].sum())
    status = "confirmed" if n else "killed"
    return Result("H5", title, status, f"{n} of {len(tab)} single-vs-combo pairs have combos {int(t['h5_gap']*100)}%+ cheaper per gram.", tab)


def h6_stockouts(obs, brand=None, t=THRESHOLDS):
    title = "Stock-outs by city (context)"
    o = _brand_only(obs, brand)
    if "availability_pct" in o.columns and o["availability_pct"].notna().any():
        o = o.assign(oos=1 - o["availability_pct"].clip(0, 100) / 100)
    elif "in_stock" in o.columns and o["in_stock"].notna().any():
        o = o.assign(oos=(o["in_stock"] == False).astype(float))  # noqa: E712
    else:
        return Result("H6", title, "no data", "No stock or availability column.")
    tab = o.groupby(["sku_id", "platform", "city"]).agg(oos_share=("oos", "mean"), observations=("oos", "size")).reset_index()
    tab["flag"] = tab["oos_share"] >= t["h6_oos_share"]
    tab["oos_share"] = tab["oos_share"].round(2)
    tab = tab.sort_values("oos_share", ascending=False)
    n = int(tab["flag"].sum())
    status = "confirmed" if n else "killed"
    return Result("H6", title, status, f"{n} of {len(tab)} SKU-city-platform cells are out of stock {int(t['h6_oos_share']*100)}%+ of the time.", tab)


def run_all(obs, price_list=None, sellers=None, brand=None):
    return [
        h1_below_trade_price(obs, price_list, brand),
        h2_price_spread(obs, brand),
        h3_unknown_sellers(obs, sellers, brand),
        h4_discount_vs_peers(obs, brand),
        h5_pack_ladder(obs, brand),
        h6_stockouts(obs, brand),
    ]
