"""Compare official drug prices across countries, straight from public price lists.

No model writes these numbers. For each drug in config/drug_prices.json the
script downloads each country's official price list, finds the product by the
list's own code (HCPCS, DIN, NHI code, CIS/UCD code, PBS code), and converts
the listed price to a standard maintenance year of treatment:

    price per dose  = unit price x units per dose
    annual cost     = price per dose x 365 / dosing interval in days
    USD             = local / World Bank market exchange rate (PA.NUS.FCRF)
    USD at PPP      = local / World Bank PPP conversion factor (PA.NUS.PPP)

Every price records its source URL, the downloaded file's SHA-256, and the row
it came from, so anyone can check it.

  python scripts/fetch_drug_prices.py            # download (or reuse cache) and write the output
  python scripts/fetch_drug_prices.py --offline  # cached files only

Writes data/drug_prices/<edition>.json and data/drug_prices/<edition>.md.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "drug_prices.json"
CACHE = ROOT / ".cache" / "drug_prices"
OUT = ROOT / "data" / "drug_prices"
USER_AGENT = "GlobalHealthcareAtlas/0.1 (research; +https://github.com/MSAltaman/globalhealthcare)"
WB = "https://api.worldbank.org/v2"
COUNTRY_ORDER = ["USA", "CAN", "JPN", "FRA", "AUS", "GBR", "CHE", "NLD"]
CURRENCY = {"USA": "USD", "CAN": "CAD", "JPN": "JPY", "FRA": "EUR", "AUS": "AUD", "GBR": "GBP", "CHE": "CHF", "NLD": "EUR"}
ASP_MARKUP = 1.06  # Medicare Part B pays ASP + 6%; the file lists the payment limit.


# ---------- download ----------

def download(source_id: str, url: str, offline: bool) -> tuple[bytes, dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{source_id}.bin"
    meta_path = CACHE / f"{source_id}.meta.json"
    if offline or (path.exists() and meta_path.exists()):
        if not path.exists():
            raise SystemExit(f"{source_id}: not cached; run without --offline")
        return path.read_bytes(), json.loads(meta_path.read_text())
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=300)
    r.raise_for_status()
    data = r.content
    meta = {"retrieved": dt.date.today().isoformat(), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    path.write_bytes(data)
    meta_path.write_text(json.dumps(meta, indent=2))
    return data, meta


# ---------- parsers: each returns {code: {"price": float, "label": str, "row": str}} ----------

def num(s) -> float | None:
    if s is None:
        return None
    s = str(s).strip().replace(" ", "")
    if not s or s.lower() in {"nan", "null", "none", "n/a"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def zip_member(data: bytes, startswith: str) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(data))
    for name in z.namelist():
        if Path(name).name.startswith(Path(startswith).name) or name == startswith:
            return z.read(name)
    raise KeyError(f"no member starting with {startswith!r} in {z.namelist()}")


def parse_us_asp(data: bytes, src: dict) -> dict:
    text = zip_member(data, src["member"]).decode("utf-8-sig", errors="replace")
    out = {}
    rows = list(csv.reader(io.StringIO(text)))
    header_i = next(i for i, r in enumerate(rows) if r and r[0].strip() == "HCPCS Code")
    for i, r in enumerate(rows[header_i + 1:], start=header_i + 2):
        if len(r) < 4 or not r[0].strip():
            continue
        limit = num(r[3])
        if limit is None:
            continue
        out[r[0].strip()] = {
            "price": limit / ASP_MARKUP,
            "label": f"{r[1].strip()} ({r[2].strip()}); payment limit {limit}",
            "row": f"line {i}",
        }
    return out


def parse_us_partd(data: bytes, src: dict) -> dict:
    out = {}
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    for i, r in enumerate(reader, start=2):
        if r.get("Mftr_Name") != "Overall":
            continue
        p = num(r.get("Avg_Spnd_Per_Dsg_Unt_Wghtd_2024"))
        if p is None:
            continue
        out[r["Brnd_Name"].strip()] = {
            "price": p,
            "label": f"{r['Brnd_Name'].strip()} ({r['Gnrc_Name'].strip()}), 2024 average spending per dosage unit",
            "row": f"line {i}",
        }
    return out


def parse_us_partd_q(data: bytes, src: dict) -> dict:
    out = {}
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    rows = [(i, r) for i, r in enumerate(reader, start=2) if r.get("Mftr_Name") == "Overall"]
    latest = max(r["Year"] for _, r in rows)
    for i, r in rows:
        if r["Year"] != latest:
            continue
        p = num(r.get("Avg_Spnd_Per_Clm"))
        if p is None:
            continue
        out[r["Brnd_Name"].strip()] = {
            "price": p,
            "label": f"{r['Brnd_Name'].strip()} ({r['Gnrc_Name'].strip()}), {latest} average spending per claim",
            "row": f"line {i}",
        }
    return out


def parse_us_nadac(data: bytes, src: dict) -> dict:
    out = {}
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace")))
    latest = {}
    for i, r in enumerate(reader, start=2):
        ndc = r["NDC"].strip()
        when = dt.datetime.strptime(r["Effective Date"].strip(), "%m/%d/%Y").date()
        if ndc not in latest or when >= latest[ndc][0]:
            latest[ndc] = (when, i, r)
    for ndc, (when, i, r) in latest.items():
        p = num(r["NADAC Per Unit"])
        if p is None:
            continue
        out[ndc] = {
            "price": p,
            "label": f"{r['NDC Description'].strip()}, NDC {ndc}, per {r['Pricing Unit'].strip()}, effective {when}",
            "row": f"line {i}",
        }
    return out


def parse_us_opps(data: bytes, src: dict) -> dict:
    import openpyxl
    z = zipfile.ZipFile(io.BytesIO(data))
    name = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(name)), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    out = {}
    for i, r in enumerate(ws.iter_rows(values_only=True), start=1):
        # Columns: HCPCS, short descriptor, status indicator, APC, ..., payment rate (6th column).
        if not r or not r[0] or len(r) < 6 or str(r[2]).strip() != "K":
            continue
        rate = num(r[5])
        if rate is None:
            continue
        out[str(r[0]).strip()] = {
            "price": rate / ASP_MARKUP,
            "label": f"{str(r[1]).strip()}; OPPS payment rate {rate}",
            "row": f"{name} row {i}",
        }
    return out


def parse_ca_bc(data: bytes, src: dict) -> dict:
    z = zipfile.ZipFile(io.BytesIO(data))
    name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
    text = z.read(name).decode("latin-1")
    out = {}
    reader = csv.reader(io.StringIO(text))
    header = [h.strip() for h in next(reader)]
    ix = {h: k for k, h in enumerate(header)}
    for i, r in enumerate(reader, start=2):
        if len(r) < len(header) - 2:
            continue
        if r[ix["Rec End Date"]].strip() != "40001230":
            continue
        din = r[ix["DIN/PIN"]].strip()
        plan = r[ix["Plan"]].strip()
        price = num(r[ix["Max Price"]])
        entry = {
            "price": price if plan != "NB" and price else None,
            "label": f"{r[ix['Brand Nm']].strip()} {r[ix['Generic Nm']].strip()}, plan {plan} ({r[ix['Pcare Plan Desc']].strip()})",
            "row": f"{name} line {i}",
        }
        # Keep a covered (priced) record over a non-benefit one for the same DIN.
        if din not in out or (out[din]["price"] is None and entry["price"] is not None):
            out[din] = entry
    return out


def parse_jp_nhi(data: bytes, src: dict) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    out = {}
    for i, r in enumerate(ws.iter_rows(values_only=True), start=1):
        if not r or r[1] is None or i == 1:
            continue
        price = num(r[12])
        if price is None:
            continue
        out[str(r[1]).strip()] = {
            "price": price,
            "label": f"{r[7]} ({r[3]}), {r[8]}",
            "row": f"sheet {ws.title} row {i}",
        }
    return out


def fr_price(s: str) -> float | None:
    # BDPM writes 1796.23 as "1,796,23": the last comma is the decimal mark.
    s = (s or "").strip()
    if not s:
        return None
    whole, _, dec = s.rpartition(",")
    return float(whole.replace(",", "") + "." + dec) if whole else float(s.replace(",", "."))


def parse_fr_bdpm(data: bytes, src: dict) -> dict:
    out = {}
    for i, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), start=1):
        f = line.split("\t")
        if len(f) < 10:
            continue
        cis, price = f[0].strip(), fr_price(f[9])
        if price is None:
            continue
        entry = {"price": price, "label": f"CIP13 {f[6].strip()}: {f[2].strip()}", "row": f"line {i}"}
        out[f[6].strip()] = entry          # exact presentation (pack) by CIP13
        out.setdefault(cis, entry)         # first priced presentation by CIS
    return out


def parse_fr_les(data: bytes, src: dict) -> dict:
    import pandas as pd
    df = pd.read_excel(io.BytesIO(data), header=0)
    df["ucd"] = df["UCD 7"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    df = df[df["Evénement"].astype(str).str.strip() == "tarif"].copy()
    df["when"] = pd.to_datetime(df["Date effet*"], errors="coerce").fillna(pd.to_datetime(df["Date publication"], errors="coerce"))
    out = {}
    for ucd, g in df.groupby("ucd"):
        g = g.sort_values("when")
        last = g.iloc[-1]
        out[ucd] = {
            "price": float(last["Prix, €"]),
            "label": f"{last['Libellé UCD']}, tariff effective {last['when'].date()}",
            "row": f"row {int(last.name) + 2}",
        }
    return out


def parse_au_pbs(data: bytes, src: dict) -> dict:
    text = zip_member(data, src["member"]).decode("utf-8-sig", errors="replace")
    out = {}
    for i, r in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        code = r["pbs_code"].strip()
        p = num(r.get("claimed_price"))
        if p is None:
            continue
        entry = {
            "price": p,
            "label": f"{r['brand_name']} {r['li_form']}, pack {r['pack_size']}, program {r['program_code']}",
            "row": f"items.csv line {i}",
        }
        out.setdefault(r["li_item_id"].strip(), entry)  # one form of the item
        out.setdefault(code, entry)                     # first form listed under the PBS code
    return out


def parse_us_mfp(data: bytes, src: dict) -> dict:
    text = zip_member(data, src["member"]).decode("utf-8-sig", errors="replace")
    out = {}
    year = dt.date.today().year
    for i, r in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        start = r.get("MFP Effective Date", "").strip()
        if not start.endswith(str(year)) or not start.startswith("1/1/"):
            continue
        p = num(r.get("NDC-9 MFP per Unit Price", "").replace("$", "").replace(",", ""))
        if p is None:
            continue
        out.setdefault(r["NDC-9"].strip(), {
            "price": p,
            "label": f"{r['Selected Drug Name'].strip()} NDC-9 {r['NDC-9'].strip()}, maximum fair price per unit from {start}",
            "row": f"line {i}",
        })
    return out


def parse_ch_sl(data: bytes, src: dict) -> dict:
    import openpyxl
    z = zipfile.ZipFile(io.BytesIO(data))
    name = next(n for n in z.namelist() if n.endswith("-de.xlsx") and "publication" in n)
    wb = openpyxl.load_workbook(io.BytesIO(z.read(name)), read_only=True, data_only=True)
    ws = wb["Datenstamm"]
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h else "" for h in next(rows)]
    ix = {h: k for k, h in enumerate(header)}
    out = {}
    for i, r in enumerate(rows, start=2):
        p = num(r[ix["Publikumspreis inkl. MwSt"]])
        if p is None:
            continue
        entry = {
            "price": p,
            "label": f"{r[ix['Handelsname']]} {r[ix['gal.Form/Dosierung']]}, {r[ix['Packung']]}; ex-factory CHF {r[ix['Fabrikabgabepreis exkl. MwSt']]}",
            "row": f"{Path(name).name} row {i}",
        }
        for key in (r[ix["GTIN"]], r[ix["packaged product ID"]]):
            if key:
                out.setdefault(str(key).strip(), entry)
    return out


def parse_uk_scmd(data: bytes, src: dict) -> dict:
    res = json.loads(data)["result"]
    recs = res["records"] if "records" in res else res["result"]["records"]
    out = {}
    for r in recs:
        q, c = float(r["q"]), float(r["c"])
        if q <= 0:
            continue
        out[str(r["VMP_SNOMED_CODE"])] = {
            "price": c / q,
            "label": f"{r['VMP_PRODUCT_NAME']}, indicative price per {r['VMP_UDFS_UNIT_OF_MEASURE_NAME'].lower()}",
            "row": f"VMP {r['VMP_SNOMED_CODE']}",
        }
    return out


def parse_nl_rmg(data: bytes, src: dict) -> dict:
    import re
    t = data.decode("utf-8", errors="ignore")
    out = {}
    for n, row in enumerate(re.findall(r"<row[^>]*>(.*?)</row>", t, re.S), start=1):
        cells = re.findall(r"<entry[^>]*?(?:/>|>(.*?)</entry>)", row, re.S)
        texts = [re.sub(r"<[^>]+>", "", c or "").strip() for c in cells]
        if len(texts) >= 3 and texts[0]:
            m = re.match(r"^([0-9.,]+) per (\S+)", texts[2])
            if m:
                out[texts[0]] = {
                    "price": float(m.group(1).replace(".", "").replace(",", ".")),
                    "label": f"{texts[0]}: maximum price per {m.group(2)}",
                    "row": f"table row {n}",
                }
    return out


PARSERS = {
    "us_asp": parse_us_asp,
    "us_mfp": parse_us_mfp,
    "us_nadac": parse_us_nadac,
    "us_opps": parse_us_opps,
    "us_partd": parse_us_partd,
    "ca_bc": parse_ca_bc,
    "jp_nhi": parse_jp_nhi,
    "jp_nhi_oral": parse_jp_nhi,
    "fr_bdpm": parse_fr_bdpm,
    "fr_les": parse_fr_les,
    "au_pbs": parse_au_pbs,
    "ch_sl": parse_ch_sl,
    "uk_scmd": parse_uk_scmd,
    "nl_rmg": parse_nl_rmg,
}


# ---------- exchange rates ----------

def wb_rates(indicator: str, year: int, countries: list[str], offline: bool) -> dict:
    cache = CACHE / f"wb_{indicator}_{year}.json"
    if cache.exists() or offline:
        return json.loads(cache.read_text())
    url = f"{WB}/country/{';'.join(countries)}/indicator/{indicator}?format=json&date={year}&per_page=100"
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    vals = {x["countryiso3code"]: x["value"] for x in r.json()[1] if x["value"] is not None}
    out = {"url": url, "values": vals}
    CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(out, indent=2))
    return out


# ---------- normalisation ----------
#
# A drug's regimen is written in its own amount unit (mg, mcg, or one treatment):
#   "year1":       [[dose, number of doses in the first 365 days], ...]
#   "maintenance": [[dose, doses per year from year 2], ...]   (absent for one-time therapies)
# A product names the item one dose is made up from (a vial, syringe, pen, tablet):
#   "item_amount": amount of drug in one item
#   "factor":      list price units in one item (e.g. 300 for an ASP priced per mg and a 300 mg
#                  vial, 15 for a BC price per mL and a 15 mL vial, 1/28 for a price per box of 28)
#   "codes":       list of codes, or {code: factor} when units differ; the cheapest item is used
#   "shareable":   true when part of an item can be used for the next dose (otherwise whole items,
#                  so vial wastage is counted, as most payers pay for the whole single-use vial)

EPS = 1e-9


def items_per_dose(dose: float, product: dict) -> float:
    n = dose / product["item_amount"]
    return n if product.get("shareable") else math.ceil(n - EPS)


def cost_of(schedule: list | None, product: dict, item_price: float) -> float | None:
    if schedule is None:
        return None
    return sum(n * items_per_dose(dose, product) * item_price for dose, n in schedule)


def price_entry(drug: dict, product: dict, parsed: dict, fx: dict, ppp: dict) -> dict:
    country = product["country"]
    entry = {"country": country, "kind": product["kind"], "source": product["source"],
             "currency": CURRENCY[country], "us_reference": bool(product.get("us_reference"))}
    if product.get("note"):
        entry["note"] = product["note"]
    codes = product.get("codes") or []
    factors = codes if isinstance(codes, dict) else {c: product.get("factor", 1) for c in codes}
    candidates = []
    for code, factor in factors.items():
        hit = parsed.get(code)
        if hit and hit["price"] is not None:
            candidates.append((hit["price"] * factor, code, factor, hit))
    if not candidates:
        entry["status"] = "not_listed" if not codes else "no_price"
        entry["codes_checked"] = list(factors)
        return entry
    item_price, code, factor, hit = min(candidates, key=lambda c: c[0])
    year1 = cost_of(drug["year1"], product, item_price)
    maint = cost_of(drug.get("maintenance"), product, item_price)
    entry.update({
        "status": "ok",
        "code": code,
        "product": hit["label"],
        "locator": hit["row"],
        "list_price": round(hit["price"], 4),
        "list_units_per_item": round(factor, 6),
        "item_amount": product["item_amount"],
        "item_price": round(item_price, 2),
        "year1_local": round(year1, 2),
        "year1_usd": round(year1 / fx[country], 0),
        "year1_usd_ppp": round(year1 / ppp[country], 0),
    })
    if maint is not None:
        entry.update({
            "maintenance_local": round(maint, 2),
            "maintenance_usd": round(maint / fx[country], 0),
            "maintenance_usd_ppp": round(maint / ppp[country], 0),
            "monthly_local": round(maint / 12, 2),
            "monthly_usd": round(maint / 12 / fx[country], 0),
        })
    if len(factors) > 1:
        entry["lowest_of"] = list(factors)
    return entry


def basis(entry: dict) -> float | None:
    """The yearly figure compared across countries: maintenance years, or the one-time treatment."""
    return entry.get("maintenance_usd", entry.get("year1_usd"))


def build(offline: bool = False) -> dict:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    parsed, sources = {}, {}
    for sid, src in cfg["sources"].items():
        data, meta = download(sid, src["url"], offline)
        parsed[sid] = PARSERS[sid](data, src)
        sources[sid] = {**src, **meta}
    year = cfg["fx"]["year"]
    fx_raw = wb_rates(cfg["fx"]["market"], year, COUNTRY_ORDER, offline)
    ppp_raw = wb_rates(cfg["fx"]["ppp"], year, COUNTRY_ORDER, offline)
    fx, ppp = fx_raw["values"], ppp_raw["values"]
    missing = [f"{d['id']} {p['country']} {p['source']} {c}"
               for d in cfg["drugs"] for p in d["products"] for c in (p.get("codes") or [])
               if c not in parsed[p["source"]] or parsed[p["source"]][c]["price"] is None]
    if missing:
        raise SystemExit("Configured codes not found in their price list (fix config/drug_prices.json):\n  " + "\n  ".join(missing))
    drugs = []
    for d in cfg["drugs"]:
        entries = [price_entry(d, p, parsed[p["source"]], fx, ppp) for p in d["products"]]
        base = [e for e in entries if e["country"] == "USA" and e["us_reference"] and e["status"] == "ok"]
        us = basis(base[0]) if base else None
        for e in entries:
            if e["status"] == "ok" and us and e["country"] != "USA":
                e["us_ratio"] = round(us / basis(e), 2)
        keep = ("id", "brand", "ingredient", "group", "care_setting", "condition", "regimen",
                "amount_unit", "year1", "maintenance", "one_time", "assumptions")
        drugs.append({k: d[k] for k in keep if k in d} | {"prices": entries})
    return {
        "edition": cfg["edition"],
        "generated": dt.date.today().isoformat(),
        "note": cfg["note"],
        "method": cfg.get("method", {}),
        "exchange_rates": {"year": year, "source": cfg["fx"]["source"],
                           "market": {"indicator": cfg["fx"]["market"], "url": fx_raw["url"], "values": fx},
                           "ppp": {"indicator": cfg["fx"]["ppp"], "url": ppp_raw["url"], "values": ppp}},
        "sources": sources,
        "drugs": drugs,
    }


def money(x) -> str:
    return "" if x is None else f"${x:,.0f}"


def label(e: dict) -> str:
    if e["country"] == "USA":
        return "USA (comparison base)" if e["us_reference"] else "USA (for reference)"
    return e["country"] + ("" if e["kind"] == "brand" else " (biosimilar, lowest)")


PEERS = ["CAN", "JPN", "FRA", "AUS", "GBR", "CHE", "NLD"]
PEER_NAMES = {"CAN": "Canada (BC)", "JPN": "Japan", "FRA": "France", "AUS": "Australia",
              "GBR": "UK (England)", "CHE": "Switzerland", "NLD": "Netherlands (max.)"}


def _pick(d: dict, country: str) -> dict | None:
    es = [e for e in d["prices"] if e["country"] == country and e["status"] == "ok"]
    return next((e for e in es if e["kind"] == "brand"), es[0] if es else None)


def _monthly(d: dict, e: dict | None):
    if not e:
        return None
    return e.get("year1_usd") if d.get("one_time") else e.get("monthly_usd")


def summary_rows(result: dict, what: str = "cost") -> list[str]:
    """what: 'cost' (monthly USD), 'diff' (US minus country, monthly USD) or 'ratio' (US ÷ country)."""
    head = "| Drug | US |" if what == "cost" else "| Drug | US per month |"
    rows = [head + " " + " | ".join(PEER_NAMES[c] for c in PEERS) + " |",
            "|---|---|" + "---|" * len(PEERS)]
    for d in result["drugs"]:
        us = next((e for e in d["prices"] if e["country"] == "USA" and e["us_reference"] and e["status"] == "ok"), None)
        usm = _monthly(d, us)
        cells = []
        for c in PEERS:
            e = _pick(d, c)
            m = _monthly(d, e)
            if m is None:
                cells.append("–")
                continue
            tag = "" if e["kind"] == "brand" else "ᵇ"
            if what == "cost":
                cells.append(money(m) + tag)
            elif what == "diff":
                cells.append((("+" if usm - m >= 0 else "−") + money(abs(usm - m))) + tag if usm is not None else "")
            else:
                cells.append(f"{e.get('us_ratio', '')}×{tag}")
        first = (money(usm) + (" once" if d.get("one_time") else "")) if usm is not None else "n/a"
        rows.append(f"| {d['brand']} | {first} | " + " | ".join(cells) + " |")
    return rows


def markdown(result: dict) -> str:
    lines = [f"# Drug price comparison, {result['edition']}", "",
             f"Generated {result['generated']} by `scripts/fetch_drug_prices.py` from official price lists. "
             f"US dollars at {result['exchange_rates']['year']} market exchange rates (World Bank); PPP columns use the World Bank "
             "GDP purchasing power parity. Monthly = maintenance-year cost ÷ 12. Ratio (×) = US cost ÷ the country's, on the "
             "maintenance year (or the one-time treatment). Public list or official prices only; confidential discounts are not included.", ""]
    for k, v in result.get("method", {}).items():
        lines.append(f"- **{k}:** {v}")
    lines += ["", "## Monthly cost in US dollars", "",
              "Maintenance-year cost ÷ 12 (one-time therapies: the single treatment). ᵇ = only a biosimilar is listed; – = not listed.", ""]
    lines += summary_rows(result, "cost") + ["", "## How much more the US pays per month, in US dollars", "",
              "US monthly cost minus the country's monthly cost (one-time therapies: per treatment).", ""]
    lines += summary_rows(result, "diff") + ["", "## US cost as a multiple of each country's", ""]
    lines += summary_rows(result, "ratio") + [""]
    for d in result["drugs"]:
        lines += [f"## {d['brand']} ({d['ingredient']})", "",
                  f"{d['condition']}. {d['regimen']}" + (f" Assumptions: {d['assumptions']}" if d.get("assumptions") else ""), "",
                  "| Country | Product | Price per item (local) | Year 1, USD | Maintenance year, USD | Monthly, USD | Maintenance year, USD at PPP | US ÷ country | Source |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for e in d["prices"]:
            if e["status"] != "ok":
                lines.append(f"| {label(e)} | {e.get('note', 'not listed in this source')} | | | | | | | {e['source']} |")
                continue
            note = f" — {e['note']}" if e.get("note") else ""
            lines.append(
                f"| {label(e)} | {e['product']}{note} | {e['currency']} {e['item_price']:,.2f} | {money(e['year1_usd'])} | "
                f"{money(e.get('maintenance_usd'))} | {money(e.get('monthly_usd'))} | {money(e.get('maintenance_usd_ppp', e.get('year1_usd_ppp')))} | "
                f"{e.get('us_ratio', '')} | {e['source']}, {e['locator']} |")
        lines.append("")
    lines += ["## Sources and what each price means", ""]
    for sid, s in result["sources"].items():
        lines.append(f"- **{sid}**: {s['title']} ({s['publisher']}). {s['price_basis']} "
                     f"Downloaded {s['retrieved']}, SHA-256 `{s['sha256'][:16]}…`. {s['url']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    result = build(offline=args.offline)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{result['edition']}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (OUT / f"{result['edition']}.md").write_text(markdown(result), encoding="utf-8")
    print("\n".join(summary_rows(result, "cost")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
