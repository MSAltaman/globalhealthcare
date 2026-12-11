import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_drug_prices as fdp  # noqa: E402

FX = {"JPN": 150.0}
PPP = {"JPN": 100.0}


def test_french_price_format():
    assert fdp.fr_price("1,796,23") == 1796.23
    assert fdp.fr_price("716,69") == 716.69
    assert fdp.fr_price("") is None


def test_num_handles_missing_values():
    assert fdp.num("N/A") is None
    assert fdp.num(" 0251.7321") == 251.7321


def test_whole_vials_are_counted_unless_shareable():
    vial = {"item_amount": 400}
    assert fdp.items_per_dose(1120, vial) == 3
    assert fdp.items_per_dose(800, vial) == 2
    assert fdp.items_per_dose(1120, {"item_amount": 400, "shareable": True}) == 2.8


def test_year1_maintenance_and_lowest_item():
    drug = {"year1": [[300, 2], [600, 2]], "maintenance": [[600, 2]]}
    product = {"country": "JPN", "source": "jp_nhi", "kind": "brand", "item_amount": 300,
               "codes": {"A": 1, "B": 0.5, "C": 1}}
    parsed = {"A": {"price": 1000.0, "label": "a", "row": "r1"},
              "B": {"price": 1800.0, "label": "b (pack of 2)", "row": "r2"},
              "C": {"price": None, "label": "c", "row": "r3"}}
    e = fdp.price_entry(drug, product, parsed, FX, PPP)
    assert e["status"] == "ok" and e["code"] == "B" and e["item_price"] == 900.0
    assert e["year1_local"] == 900.0 * (2 * 1 + 2 * 2)
    assert e["maintenance_local"] == 900.0 * 4
    assert e["monthly_usd"] == round(3600 / 12 / 150.0)
    assert e["maintenance_usd_ppp"] == round(3600 / 100.0)


def test_one_time_therapy_has_no_maintenance():
    drug = {"year1": [[1, 1]], "one_time": True}
    product = {"country": "JPN", "source": "jp_nhi", "kind": "brand", "item_amount": 1, "codes": ["Z"]}
    e = fdp.price_entry(drug, product, {"Z": {"price": 150000.0, "label": "z", "row": "r"}}, FX, PPP)
    assert e["year1_usd"] == 1000 and "maintenance_usd" not in e
    assert fdp.basis(e) == 1000


def test_unlisted_product_is_reported_not_priced():
    e = fdp.price_entry({"year1": [[1, 1]]}, {"country": "JPN", "source": "jp_nhi", "codes": [], "item_amount": 1, "kind": "brand"},
                        {}, FX, PPP)
    assert e["status"] == "not_listed" and "year1_usd" not in e


def test_config_is_consistent():
    cfg = json.loads((ROOT / "config" / "drug_prices.json").read_text(encoding="utf-8"))
    for d in cfg["drugs"]:
        refs = [p for p in d["products"] if p["country"] == "USA" and p.get("us_reference")]
        assert len(refs) == 1, d["id"]
        assert d.get("one_time") or d.get("maintenance"), d["id"]
        for p in d["products"]:
            assert p["source"] in cfg["sources"] and p["source"] in fdp.PARSERS
            assert cfg["sources"][p["source"]]["country"] == p["country"], (d["id"], p["source"])
            assert p["item_amount"] > 0
