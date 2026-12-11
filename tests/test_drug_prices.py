import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_drug_prices as fdp  # noqa: E402


def test_french_price_format():
    assert fdp.fr_price("1,796,23") == 1796.23
    assert fdp.fr_price("716,69") == 716.69
    assert fdp.fr_price("") is None


def test_num_handles_missing_values():
    assert fdp.num("N/A") is None
    assert fdp.num(" 0251.7321") == 251.7321


def test_annual_cost_and_lowest_biosimilar():
    drug = {"interval_days": 84}
    product = {"country": "JPN", "source": "jp_nhi", "codes": ["A", "B", "C"], "units_per_dose": 1, "kind": "biosimilar"}
    parsed = {"A": {"price": 130000.0, "label": "a", "row": "r1"},
              "B": {"price": 129689.0, "label": "b", "row": "r2"},
              "C": {"price": None, "label": "c", "row": "r3"}}
    e = fdp.annual_entry(drug, product, parsed, {"JPN": 150.0}, {"JPN": 100.0})
    assert e["status"] == "ok" and e["code"] == "B"
    assert e["annual_local"] == round(129689.0 * 365 / 84, 2)
    assert e["annual_usd"] == round(129689.0 * 365 / 84 / 150.0, 0)
    assert e["annual_usd_ppp"] == round(129689.0 * 365 / 84 / 100.0, 0)


def test_unlisted_product_is_reported_not_priced():
    e = fdp.annual_entry({"interval_days": 28},
                         {"country": "JPN", "source": "jp_nhi", "codes": [], "units_per_dose": 1, "kind": "brand"},
                         {}, {"JPN": 150.0}, {"JPN": 100.0})
    assert e["status"] == "not_listed" and "annual_usd" not in e


def test_config_is_consistent():
    cfg = json.loads((ROOT / "config" / "drug_prices.json").read_text(encoding="utf-8"))
    for d in cfg["drugs"]:
        refs = [p for p in d["products"] if p["country"] == "USA" and p.get("us_reference")]
        assert len(refs) == 1, d["id"]
        for p in d["products"]:
            assert p["source"] in cfg["sources"] and p["source"] in fdp.PARSERS
            assert cfg["sources"][p["source"]]["country"] == p["country"]
