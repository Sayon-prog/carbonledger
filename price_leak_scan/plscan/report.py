"""Write the scan: a one-page Markdown summary plus one CSV per check."""
from pathlib import Path

import pandas as pd

STATUS_WORD = {"confirmed": "Found", "killed": "Not found", "unclear": "Unclear", "no data": "No data"}


def _md_table(df, n=8):
    if df is None or df.empty:
        return "_No rows._\n"
    d = df.head(n).copy()
    for c in d.columns:
        if d[c].dtype == float:
            d[c] = d[c].map(lambda v: "" if pd.isna(v) else f"{v:,.2f}")
    head = "| " + " | ".join(map(str, d.columns)) + " |"
    sep = "| " + " | ".join("---" for _ in d.columns) + " |"
    body = "\n".join("| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |" for row in d.itertuples(index=False))
    return "\n".join([head, sep, body]) + "\n"


def write_report(results, obs, out_dir, brand=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    period = f"{obs['date'].min():%d %b %Y} to {obs['date'].max():%d %b %Y}"
    lines = [
        f"# Price Leak Scan{': ' + brand if brand else ''}",
        "",
        f"Data: {len(obs):,} observations, {obs['sku_id'].nunique()} SKUs, "
        f"{obs['platform'].nunique()} platforms, {obs['city'].nunique()} cities, {period}. "
        "Source: the brand's own platform exports and price list.",
        "",
        "## Scorecard",
        "",
        "| Check | Result | What we saw |",
        "| --- | --- | --- |",
    ]
    for r in results:
        lines.append(f"| {r.code}. {r.title} | {STATUS_WORD[r.status]} | {r.summary} |")
    total = sum(r.rupees for r in results if r.rupees)
    if total:
        lines += ["", f"**Estimated price gap on units sold in this period: Rs {total:,.0f}.** "
                      "This is the difference between selling price and retailer landing price, times units sold, "
                      "for observations below retailer landing. It shows where to look; the audit proves the cause."]
    for r in results:
        lines += ["", f"## {r.code}. {r.title}", "", r.summary, "", _md_table(r.table)]
        if not r.table.empty:
            r.table.to_csv(out / f"{r.code.lower()}_detail.csv", index=False)
    lines += ["", "## Caveats", "",
              "- A finding is consistent with a leak, not proof of one. Platform-funded discounts look the same as brand-funded ones.",
              "- Prices on sold-out listings are excluded from H1 and H2.",
              "- Nothing is reported on fewer than 30 observations."]
    (out / "scan.md").write_text("\n".join(lines), encoding="utf-8")
    return out / "scan.md"
