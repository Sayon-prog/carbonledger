"""End-to-end tests on the synthetic sample, which has known planted leaks."""
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plscan.checks import run_all  # noqa: E402
from plscan.load import load_observations, load_price_list, load_sellers, parse_pack_grams  # noqa: E402
from plscan.schema import OBSERVATION_FIELDS, build_mapping  # noqa: E402

SAMPLE = ROOT / "sample"


@pytest.fixture(scope="module")
def results():
    subprocess.run([sys.executable, str(SAMPLE / "make_sample.py")], check=True, capture_output=True)
    obs = load_observations([SAMPLE / "quickcommerce_export.csv", SAMPLE / "amazon_export.csv"])
    pl = load_price_list(SAMPLE / "price_list.csv")
    sellers = load_sellers(SAMPLE / "authorised_sellers.csv")
    return obs, {r.code: r for r in run_all(obs, pl, sellers)}


def test_mapping_handles_portal_headers():
    m = build_mapping(["Order Date", "Item Id", "Selling Price", "Customer City", "Sold By", "PTR"], OBSERVATION_FIELDS)
    assert m == {"Order Date": "date", "Item Id": "sku_id", "Selling Price": "selling_price",
                 "Customer City": "city", "Sold By": "seller"}


@pytest.mark.parametrize("text,grams,count", [("52 g", 52, 1), ("1 kg", 1000, 1), ("3 x 52 g", 156, 3), ("500ml", 500, 1)])
def test_pack_parsing(text, grams, count):
    assert parse_pack_grams(text) == (grams, count)


def test_both_files_load_with_their_own_date_formats(results):
    obs, _ = results
    assert set(obs["platform"]) == {"Blinkit", "Zepto", "Amazon"}
    assert obs["date"].notna().all()
    assert obs["date"].min() == pd.Timestamp("2026-12-01")


def test_h1_finds_planted_below_trade_price(results):
    _, r = results
    h1 = r["H1"]
    assert h1.status == "confirmed"
    hit = h1.table[(h1.table.sku_id == "SS-CHIPS-52") & (h1.table.platform == "Zepto") & (h1.table.city == "Mumbai")]
    assert bool(hit["flag"].iloc[0]) and hit["longest_run_days"].iloc[0] == 5
    assert h1.rupees > 0


def test_h1_ignores_normal_discounting(results):
    _, r = results
    puffs = r["H1"].table[r["H1"].table.sku_id == "SS-PUFFS-60"]
    assert not puffs["flag"].any()


def test_h3_flags_unknown_undercutting_seller(results):
    _, r = results
    assert r["H3"].status == "confirmed"
    unknown = r["H3"].table[r["H3"].table.authorised == False]  # noqa: E712
    assert list(unknown["seller"]) == ["QuickDeals Traders"]


def test_h4_reports_no_data_without_peers(results):
    _, r = results
    assert r["H4"].status == "no data"


def test_h5_and_h6_find_planted_issues(results):
    _, r = results
    assert r["H5"].status == "confirmed"
    h6 = r["H6"].table
    top = h6.iloc[0]
    assert (top.sku_id, top.platform, top.city) == ("SS-RINGS-30", "Blinkit", "Bengaluru")


def test_cli_writes_report(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "run.py"), "--obs", str(SAMPLE / "quickcommerce_export.csv"),
                    str(SAMPLE / "amazon_export.csv"), "--price-list", str(SAMPLE / "price_list.csv"),
                    "--out", str(tmp_path)], check=True, capture_output=True)
    text = (tmp_path / "scan.md").read_text()
    assert "## Scorecard" in text and (tmp_path / "h1_detail.csv").exists()
