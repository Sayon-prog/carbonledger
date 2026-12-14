"""Run a Price Leak Scan on a brand's own exports.

Usage:
  python run.py --obs blinkit.xlsx zepto.csv amazon.csv --price-list price_list.xlsx \
                [--sellers authorised_sellers.csv] [--brand "Yellow Diamond"] --out out/
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from plscan.checks import run_all  # noqa: E402
from plscan.load import load_observations, load_price_list, load_sellers  # noqa: E402
from plscan.report import write_report  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obs", nargs="+", required=True, help="Platform exports (CSV or Excel)")
    ap.add_argument("--price-list", help="Brand price list with retailer/distributor landing price")
    ap.add_argument("--sellers", help="Authorised seller list")
    ap.add_argument("--brand", help="Client brand name, when exports include peer brands")
    ap.add_argument("--out", default="out")
    a = ap.parse_args(argv)

    obs = load_observations(a.obs)
    pl = load_price_list(a.price_list) if a.price_list else None
    sellers = load_sellers(a.sellers) if a.sellers else None
    results = run_all(obs, pl, sellers, a.brand)
    path = write_report(results, obs, a.out, a.brand)
    for r in results:
        print(f"{r.code} {r.status:10s} {r.summary}")
    print(f"Report: {path}")


if __name__ == "__main__":
    main()
