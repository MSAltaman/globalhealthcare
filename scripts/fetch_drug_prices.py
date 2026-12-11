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
COUNTRY_ORDER = ["USA", "CAN", "JPN", "FRA", "AUS"]
CURRENCY = {"USA": "USD", "CAN": "CAD", "JPN": "JPY", "FRA": "EUR", "AUS": "AUD"}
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
        # One pack of one syringe/pen per CIS for these drugs; keep the first priced presentation.
        out.setdefault(cis, {"price": price, "label": f"CIP13 {f[6].strip()}: {f[2].strip()}", "row": f"line {i}"})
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
        if p is None or code in out:
            continue
        out[code] = {
            "price": p,
            "label": f"{r['brand_name']} {r['li_form']}, pack {r['pack_size']}, program {r['program_code']}",
            "row": f"items.csv line {i}",
        }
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


PARSERS = {
    "us_asp": parse_us_asp,
    "us_mfp": parse_us_mfp,
    "us_partd_q": parse_us_partd_q,
    "us_partd": parse_us_partd,
    "ca_bc": parse_ca_bc,
    "jp_nhi": parse_jp_nhi,
    "fr_bdpm": parse_fr_bdpm,
    "fr_les": parse_fr_les,
    "au_pbs": parse_au_pbs,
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

def doses_per_year(interval_days: float) -> float:
    return 365.0 / interval_days


def annual_entry(drug: dict, product: dict, parsed: dict, fx: dict, ppp: dict) -> dict:
    country = product["country"]
    entry = {"country": country, "kind": product["kind"], "source": product["source"], "currency": CURRENCY[country],
             "us_reference": bool(product.get("us_reference"))}
    if product.get("note"):
        entry["note"] = product["note"]
    candidates = []
    for code in product["codes"]:
        hit = parsed.get(code)
        if hit and hit["price"] is not None:
            candidates.append((hit["price"], code, hit))
    if not candidates:
        entry["status"] = "not_listed" if not product["codes"] else "no_price"
        entry["codes_checked"] = product["codes"]
        return entry
    price, code, hit = min(candidates, key=lambda c: c[0])
    per_dose = price * product["units_per_dose"]
    annual = per_dose * doses_per_year(drug["interval_days"])
    entry.update({
        "status": "ok",
        "code": code,
        "product": hit["label"],
        "locator": hit["row"],
        "unit_price": round(price, 4),
        "units_per_dose": product["units_per_dose"],
        "price_per_dose": round(per_dose, 2),
        "annual_local": round(annual, 2),
        "annual_usd": round(annual / fx[country], 0),
        "annual_usd_ppp": round(annual / ppp[country], 0),
        "monthly_local": round(annual / 12, 2),
        "monthly_usd": round(annual / 12 / fx[country], 0),
    })
    if len(product["codes"]) > 1:
        entry["lowest_of"] = product["codes"]
    return entry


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
    drugs = []
    for d in cfg["drugs"]:
        entries = [annual_entry(d, p, parsed[p["source"]], fx, ppp) for p in d["products"]]
        us = [e for e, p in zip(entries, d["products"]) if p["country"] == "USA" and p.get("us_reference") and e["status"] == "ok"]
        us_annual = us[0]["annual_usd"] if us else None
        for e in entries:
            if e["status"] == "ok" and us_annual and e["country"] != "USA":
                e["us_ratio"] = round(us_annual / e["annual_usd"], 2)
        drugs.append({k: d[k] for k in ("id", "brand", "ingredient", "condition", "regimen", "dose_mg", "interval_days")}
                     | {"doses_per_year": round(doses_per_year(d["interval_days"]), 2), "prices": entries})
    return {
        "edition": cfg["edition"],
        "generated": dt.date.today().isoformat(),
        "note": cfg["note"],
        "exchange_rates": {"year": year, "source": cfg["fx"]["source"],
                           "market": {"indicator": cfg["fx"]["market"], "url": fx_raw["url"], "values": fx},
                           "ppp": {"indicator": cfg["fx"]["ppp"], "url": ppp_raw["url"], "values": ppp}},
        "sources": sources,
        "drugs": drugs,
    }


def money(x: float) -> str:
    return f"${x:,.0f}"


def markdown(result: dict) -> str:
    lines = [f"# Drug price comparison, {result['edition']}", "",
             f"Generated {result['generated']} by `scripts/fetch_drug_prices.py`. "
             "Monthly (annual ÷ 12) and annual cost of one patient's maintenance treatment at each country's official public price, "
             f"in US dollars at {result['exchange_rates']['year']} market exchange rates "
             "(World Bank). Ratio = US annual cost divided by the country's. Confidential discounts are not included.", ""]
    for d in result["drugs"]:
        lines += [f"## {d['brand']} ({d['ingredient']})", "", f"{d['condition']}: {d['regimen']} ({d['doses_per_year']} doses a year).", "",
                  "| Country | Product | Price per dose (local) | Monthly (local) | Monthly, USD | Annual, USD | Annual, USD at PPP | US ÷ country | Source |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for e in d["prices"]:
            kind = "" if e["kind"] == "brand" else " (biosimilar, lowest)"
            if e["country"] == "USA":
                kind = " (comparison base)" if e.get("us_reference") else " (for reference)"
            if e["status"] != "ok":
                lines.append(f"| {e['country']}{kind} | {e.get('note', 'not listed')} | | | | | | | {e['source']} |")
                continue
            lines.append(
                f"| {e['country']}{kind} | {e['product']}{' — ' + e['note'] if e.get('note') else ''} | {e['currency']} {e['price_per_dose']:,.2f} | "
                f"{e['currency']} {e['monthly_local']:,.0f} | {money(e['monthly_usd'])} | {money(e['annual_usd'])} | {money(e['annual_usd_ppp'])} | "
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
    for d in result["drugs"]:
        for e in d["prices"]:
            if e["status"] == "ok":
                print(f"{d['brand']:8} {e['country']} {e['kind']:10} {e['currency']} {e['price_per_dose']:>12,.2f}/dose  ${e['annual_usd']:>10,.0f}/yr  ratio {e.get('us_ratio', '-')}")
            else:
                print(f"{d['brand']:8} {e['country']} {e['kind']:10} {e['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
