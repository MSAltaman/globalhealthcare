"""Pull comparable indicators straight from the World Bank, WHO GHO and OECD APIs.

No model ever writes these numbers. For each country and indicator the script
keeps the most recent non-empty value, its year, the API URL it came from, and
the original source organization (e.g. WHO Global Health Expenditure Database).

  python scripts/fetch_indicators.py              # every country in config/countries.json
  python scripts/fetch_indicators.py DEU JPN MEX  # selected countries
  python scripts/fetch_indicators.py --stats-only  # refresh only the OECD and Eurostat entries of
                                                   # existing files (no World Bank calls); --oecd-only
                                                   # is the old name. OECD_CACHE=<dir> reuses downloaded
                                                   # <dataflow id>.csv files
  python scripts/fetch_indicators.py --growth-only  # refresh only the cost growth series (health
                                                   # spending, consumer prices, GDP per person)
  python scripts/fetch_indicators.py --spending-only  # refresh only spending by provider and by
                                                     # function (OECD) in every saved country file

Writes data/indicators/<ISO3>.json.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import derived  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config" / "indicators.json").read_text(encoding="utf-8"))
OUT = ROOT / "data" / "indicators"
API = "https://api.worldbank.org/v2"
GHO = "https://ghoapi.azureedge.net/api"
# Rows representing the whole population (not split by sex or urban/rural).
GHO_TOTAL_DIMS = {None, "SEX_BTSX", "RESIDENCEAREATYPE_TOTL", "BOTHSEXES", "TOTL"}
USER_AGENT = "GlobalHealthcareAtlas/0.1 (research; +https://github.com/MSAltaman/globalhealthcare)"

# Not covered by World Bank / WHO series.
UNSUPPORTED = {"TWN"}


def all_countries() -> list[str]:
    cfg = json.loads((ROOT / "config" / "countries.json").read_text(encoding="utf-8"))
    codes = [cfg["baseline"]["iso3"]]
    for wave in cfg["waves"]:
        codes += [c["iso3"] for c in wave["countries"]]
    return codes


def series_url(iso3: str, indicator: str, start: int, end: int) -> str:
    return f"{API}/country/{iso3}/indicator/{indicator}?format=json&date={start}:{end}&per_page=100"


def latest_value(payload: list) -> dict | None:
    """Return the most recent non-null observation from a World Bank response."""
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return None
    rows = [r for r in payload[1] if r.get("value") is not None]
    if not rows:
        return None
    row = max(rows, key=lambda r: int(r["date"]))
    return {"value": row["value"], "year": int(row["date"])}


def gho_latest(payload: dict, dim2: str | None = None, max_year: int | None = None) -> dict | None:
    """Most recent whole-population value up to max_year from a WHO GHO OData response."""
    cutoff = dt.date.today().year if max_year is None else max_year
    allowed_dim2 = {dim2} if dim2 else {None, "", "AGEGROUP_YEARS18-PLUS", "YEARS18-PLUS"}
    rows = [r for r in payload.get("value", [])
            if r.get("NumericValue") is not None
            and r.get("Dim1") in GHO_TOTAL_DIMS
            and r.get("Dim2") in allowed_dim2
            and int(r["TimeDim"]) <= cutoff]
    if not rows:
        return None
    row = max(rows, key=lambda r: int(r["TimeDim"]))
    return {"value": row["NumericValue"], "year": int(row["TimeDim"])}


MAX_DATA_AGE_YEARS = 10  # same current-data rule as validate.py
OECD = "https://sdmx.oecd.org/public/rest/data"
_oecd_cache: dict[str, list[dict]] = {}


def oecd_rows(dataflow: str, start: int, session) -> list[dict]:
    """All rows of an OECD SDMX dataflow since `start`, as labelled CSV records (cached per run)."""
    if dataflow not in _oecd_cache:
        import csv
        import io
        import os
        cached = Path(os.environ.get("OECD_CACHE", "/nonexistent")) / (dataflow.split(",")[1] + ".csv")
        if cached.exists():
            _oecd_cache[dataflow] = list(csv.DictReader(io.StringIO(cached.read_text(encoding="utf-8-sig"))))
            return _oecd_cache[dataflow]
        url = f"{OECD}/{dataflow}/all?startPeriod={start}&dimensionAtObservation=AllDimensions&format=csvfilewithlabels"
        resp = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=180)
        resp.raise_for_status()
        _oecd_cache[dataflow] = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    return _oecd_cache[dataflow]


def oecd_latest(rows: list[dict], iso3: str, filters: dict) -> dict | None:
    """Most recent value for one country matching every label filter."""
    best = None
    for r in rows:
        if r.get("REF_AREA") != iso3 or not r.get("OBS_VALUE"):
            continue
        if any(r.get(k) != v for k, v in filters.items()):
            continue
        year = int(r["TIME_PERIOD"][:4])
        if best is None or year > best["year"]:
            best = {"value": float(r["OBS_VALUE"]), "year": year}
    return best


def financing_mix(rows: list[dict], iso3: str, spec: dict, min_year: int = 0) -> dict | None:
    """Revenue sources of all health financing, % of GDP, for the latest year with a total.

    Rows are OECD SHA revenue records (FINANCING_SCHEME_REV codes). Each segment
    sums its codes; a segment with `residual_of` also takes whatever its parent
    codes report beyond their listed sub-codes, so the segments add up to the total.
    """
    by_year: dict[int, dict[str, float]] = {}
    for r in rows:
        if r.get("REF_AREA") != iso3 or not r.get("OBS_VALUE"):
            continue
        if any(r.get(k) != v for k, v in spec["filters"].items()):
            continue
        by_year.setdefault(int(r["TIME_PERIOD"][:4]), {})[r["FINANCING_SCHEME_REV"]] = float(r["OBS_VALUE"])
    years = [y for y, v in by_year.items() if "_T" in v and y >= min_year]
    if not years:
        return None
    year = max(years)
    vals = by_year[year]
    segs = {g["id"]: sum(vals.get(c, 0.0) for c in g["codes"]) for g in spec["segments"]}
    for g in spec["segments"]:  # a parent reported without any breakdown
        p = g.get("unsplit_of")
        if p and p in vals and not any(k.startswith(p) and k != p for k in vals):
            segs[g["id"]] = vals[p]
    for g in spec["segments"]:
        if "residual_of" not in g:
            continue
        parents = g["residual_of"].split("+")
        parent_total = sum(vals.get(c, 0.0) for c in parents)
        siblings = [h["id"] for h in spec["segments"] if all(any(c.startswith(p) for p in parents) for c in h["codes"])]
        segs[g["id"]] += max(0.0, parent_total - sum(segs[h] for h in siblings))
    return {
        "year": year,
        "total_pct_gdp": vals["_T"],
        "segments": [{"id": g["id"], "label": g["label"], "pct_gdp": round(segs[g["id"]], 3)} for g in spec["segments"]],
    }


def oecd_query(dataflow: str, key: str, start: int, session) -> list[dict]:
    """Rows of an OECD SDMX dataflow for one series key (all countries), as labelled CSV records (cached per run)."""
    cache_key = dataflow + "/" + key
    if cache_key not in _oecd_cache:
        import csv
        import io
        url = f"{OECD}/{dataflow}/{key}?startPeriod={start}&dimensionAtObservation=AllDimensions&format=csvfilewithlabels"
        resp = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=180)
        resp.raise_for_status()
        _oecd_cache[cache_key] = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    return _oecd_cache[cache_key]


def _segment_values(vals: dict[str, float], segments: list[dict]) -> dict[str, float]:
    """Sum each segment's codes. A `rest_of` segment takes its parent code minus the listed
    children (all of the parent when no child is reported); the `residual` segment also takes
    whatever is left of the total, so the segments add up to it."""
    out: dict[str, float] = {}
    for s in segments:
        if "codes" in s:
            codes = [c for c in s["codes"] if c in vals] or [c for c in s.get("alt", []) if c in vals]
            out[s["id"]] = sum(vals[c] for c in codes)
        else:
            parent = vals.get(s["rest_of"])
            out[s["id"]] = 0.0 if parent is None else max(0.0, parent - sum(vals.get(c, 0.0) for c in s["children"]))
    if "_T" in vals:
        rest = vals["_T"] - sum(out.values())
        for s in segments:
            if s.get("residual") and rest > 0:
                out[s["id"]] += rest
    return out


def spending_breakdown(rows: list[dict], iso3: str, spec: dict, min_year: int = 0) -> dict | None:
    """Current health spending split by provider or by function for the latest year with a total:
    each segment's share of spending (%) and dollars per person (PPP, current prices)."""
    by_year: dict[int, dict[str, dict[str, float]]] = {}
    for r in rows:
        if r.get("REF_AREA") != iso3 or not r.get("OBS_VALUE"):
            continue
        unit = {"PT_EXP_HLTH": "pct", "USD_PPP_PS": "usd"}.get(r.get("UNIT_MEASURE"))
        if not unit or (unit == "usd" and r.get("PRICE_BASE") != "V"):
            continue
        by_year.setdefault(int(r["TIME_PERIOD"][:4]), {}).setdefault(unit, {})[r[spec["dim"]]] = float(r["OBS_VALUE"])
    years = [y for y, v in by_year.items() if y >= min_year and "_T" in v.get("pct", {}) and len(v["pct"]) > 1]
    if not years:
        return None
    year = max(years)
    pct = _segment_values(by_year[year]["pct"], spec["segments"])
    usd_vals = by_year[year].get("usd", {})
    usd = _segment_values(usd_vals, spec["segments"]) if "_T" in usd_vals else None
    return {
        "year": year,
        "total_usd_per_person": round(usd_vals["_T"], 1) if "_T" in usd_vals else None,
        "segments": [{"id": s["id"], "label": s["label"], "pct": round(pct[s["id"]], 3),
                      "usd_per_person": round(usd[s["id"]], 1) if usd else None} for s in spec["segments"]],
    }


def spending_records(iso3: str, start: int, session) -> dict:
    """The spending_by_provider and spending_by_function entries of a country file."""
    sp = CONFIG.get("oecd_spending")
    out = {}
    if not sp:
        return out
    min_year = dt.date.today().year - MAX_DATA_AGE_YEARS
    for name in ("by_provider", "by_function"):
        spec = sp[name]
        try:
            rows = oecd_query(sp["dataflow"], spec["key"], start, session)
            mix = spending_breakdown(rows, iso3, spec, min_year)
        except Exception as e:
            print(f"  {iso3} spending {name}: {e}; recorded as missing")
            mix = None
        out["spending_" + name] = {"source": sp["source"], "label": spec["label"], "note": sp["note"],
                                   "api_url": f"{OECD}/{sp['dataflow']}/{spec['key']}", **(mix or {"year": None})}
    return out


def wb_series(iso3: str, indicator: str, start: int, end: int, session) -> dict[int, float]:
    """Every non-null yearly value of a World Bank series for one country, {year: value}."""
    out: dict[int, float] = {}
    page, pages = 1, 1
    while page <= pages:
        payload = get_json(series_url(iso3, indicator, start, end) + f"&page={page}", session)
        if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
            break
        pages = payload[0].get("pages", 1)
        for r in payload[1]:
            if r.get("value") is not None:
                out[int(r["date"])] = float(r["value"])
        page += 1
    return out


def cost_growth_record(iso3: str, session) -> dict | None:
    """Yearly series to compare health spending growth with inflation and the economy:
    health spending per person (national currency, current prices), real health spending per
    person (OECD, 2020 PPP dollars), health spending as % of GDP, consumer prices and GDP per
    person in national currency."""
    spec = CONFIG.get("cost_growth")
    if not spec:
        return None
    start, end = spec["start_year"], dt.date.today().year
    oecd: dict[str, dict[int, float]] = {"XDC_PS": {}, "USD_PPP_PS": {}, "PT_B1GQ": {}}
    try:
        for r in oecd_query(spec["oecd_dataflow"], spec["oecd_key"], start, session):
            if r.get("REF_AREA") != iso3 or not r.get("OBS_VALUE"):
                continue
            unit, price = r.get("UNIT_MEASURE"), r.get("PRICE_BASE")
            if (unit == "XDC_PS" and price == "V") or (unit == "USD_PPP_PS" and price == "Q") or unit == "PT_B1GQ":
                oecd[unit][int(r["TIME_PERIOD"][:4])] = float(r["OBS_VALUE"])
    except Exception as e:
        print(f"  {iso3} cost growth (OECD): {e}; using World Bank only")
    wb = {}
    for key, ind in spec["world_bank"].items():
        try:
            wb[key] = wb_series(iso3, ind, start, end, session)
        except Exception as e:
            print(f"  {iso3} cost growth ({ind}): {e}; recorded as missing")
            wb[key] = {}
    years = sorted(set(oecd["XDC_PS"]) | set(oecd["USD_PPP_PS"]) | set(wb["cpi"]) | set(wb["gdp_pc_lcu"]))
    if not years:
        return None
    rows = {"year": [], "health_pc_lcu": [], "health_pc_basis": [], "health_pc_ppp_real": [], "health_pct_gdp": [], "cpi": [], "gdp_pc_lcu": []}
    for y in years:
        gdp_pc = wb["gdp_pc_lcu"].get(y)
        share = oecd["PT_B1GQ"].get(y, wb["health_pct_gdp"].get(y))
        if y in oecd["XDC_PS"]:
            hpc, basis = oecd["XDC_PS"][y], "oecd"
        elif share is not None and gdp_pc is not None and y in wb["health_pct_gdp"]:
            hpc, basis = share / 100 * gdp_pc, "computed"
        else:
            hpc, basis = None, None
        rows["year"].append(y)
        rows["health_pc_lcu"].append(round(hpc, 2) if hpc is not None else None)
        rows["health_pc_basis"].append(basis)
        rows["health_pc_ppp_real"].append(round(oecd["USD_PPP_PS"][y], 1) if y in oecd["USD_PPP_PS"] else None)
        rows["health_pct_gdp"].append(round(share, 3) if share is not None else None)
        rows["cpi"].append(round(wb["cpi"][y], 3) if y in wb["cpi"] else None)
        rows["gdp_pc_lcu"].append(round(gdp_pc, 2) if gdp_pc is not None else None)
    return {"source": spec["source"], "note": spec["note"], "retrieved": dt.date.today().isoformat(),
            "api_url": f"{OECD}/{spec['oecd_dataflow']}/{spec['oecd_key']}", "series": rows}


_reference: dict | None = None


def reference_value(indicator: str, iso3: str) -> dict | None:
    """Fallback when the per-country World Bank call fails: the same series from
    the worldwide pull in data/reference.json (scripts/fetch_reference.py)."""
    global _reference
    if _reference is None:
        path = ROOT / "data" / "reference.json"
        _reference = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    ind = _reference.get("indicators", {}).get(indicator, {})
    rec = ind.get("values", {}).get(iso3)
    if not rec or rec.get("value") is None:
        return None
    return {"value": rec["value"], "year": rec["year"], "retrieved": _reference.get("retrieved", "unknown date"),
            "api_url": f"{API}/country/all/indicator/{indicator}?format=json&mrnev=1"}


def source_org(meta_payload: list) -> str | None:
    try:
        return meta_payload[1][0].get("sourceOrganization")
    except (IndexError, TypeError, AttributeError):
        return None


def get_json(url: str, session, attempts: int = 4, timeout: int = 90):
    """GET JSON with retries on timeouts, connection errors and non-200 replies."""
    import requests

    last: Exception | None = None
    for attempt in range(attempts):
        try:
            resp = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            last = requests.HTTPError(f"{resp.status_code} for {url}")
        except (requests.Timeout, requests.ConnectionError) as e:
            last = e
        time.sleep(3 * (attempt + 1))
    raise last


def oecd_records(iso3: str, start: int, session) -> list[dict]:
    recs = []
    for ind in CONFIG.get("oecd", []):
        latest = oecd_latest(oecd_rows(ind["dataflow"], start, session), iso3, ind["filters"])
        if latest and latest["year"] < dt.date.today().year - MAX_DATA_AGE_YEARS:
            latest = None
        recs.append({
            "id": ind["id"],
            "label": ind["label"],
            "unit": ind["unit"],
            "group": ind["group"],
            "value": latest["value"] if latest else None,
            "year": latest["year"] if latest else None,
            "original_source": "OECD Health Statistics",
            "api_url": f"{OECD}/{ind['dataflow']}/all",
        })
    return recs


EUROSTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
# Eurostat geo codes for atlas countries it covers (EU, EFTA and candidates); Greece is EL.
EUROSTAT_GEO = {
    "AUT": "AT", "BEL": "BE", "BGR": "BG", "CHE": "CH", "CYP": "CY", "CZE": "CZ", "DEU": "DE", "DNK": "DK",
    "EST": "EE", "GRC": "EL", "ESP": "ES", "FIN": "FI", "FRA": "FR", "HRV": "HR", "HUN": "HU", "IRL": "IE",
    "ISL": "IS", "ITA": "IT", "LTU": "LT", "LUX": "LU", "LVA": "LV", "MLT": "MT", "NLD": "NL", "NOR": "NO",
    "POL": "PL", "PRT": "PT", "ROU": "RO", "SWE": "SE", "SVN": "SI", "SVK": "SK", "TUR": "TR",
}


def eurostat_latest(payload: dict) -> dict | None:
    """Most recent value from a Eurostat JSON-stat reply in which every dimension but time has one value."""
    if not isinstance(payload, dict) or "dimension" not in payload:
        return None
    times = payload["dimension"]["time"]["category"]["index"]  # {"2024": 0, ...}
    values = payload.get("value", {})
    best = None
    for year, pos in times.items():
        v = values.get(str(pos))
        if v is not None and (best is None or int(year) > best["year"]):
            best = {"value": v, "year": int(year)}
    return best


def eurostat_records(iso3: str, start: int, session) -> list[dict]:
    recs = []
    for ind in CONFIG.get("eurostat", []):
        latest = None
        url = None
        geo = EUROSTAT_GEO.get(iso3)
        if geo:
            params = "&".join(f"{k}={v}" for k, v in ind["filters"].items())
            url = f"{EUROSTAT}/{ind['dataset']}?geo={geo}&{params}&sinceTimePeriod={start}&lang=en"
            try:
                latest = eurostat_latest(get_json(url, session))
            except Exception as e:
                print(f"  {iso3} {ind['id']}: {e}; recorded as missing")
            if latest and latest["year"] < dt.date.today().year - MAX_DATA_AGE_YEARS:
                latest = None
        recs.append({
            "id": ind["id"], "label": ind["label"], "unit": ind["unit"], "group": ind["group"],
            "value": latest["value"] if latest else None,
            "year": latest["year"] if latest else None,
            "original_source": "Eurostat, " + ind["source_label"],
            "api_url": url,
        })
    return recs


def who_records(iso3: str, session) -> list[dict]:
    """Fetch all configured WHO Global Health Observatory indicators for one country."""
    records = []
    for ind in CONFIG.get("who_gho", []):
        url = f"{GHO}/{ind['id']}?$filter=SpatialDim eq '{iso3}'"
        try:
            latest = gho_latest(get_json(url, session), dim2=ind.get("dim2"))
        except Exception as e:
            print(f"  {iso3} {ind['id']}: {e}; recorded as missing")
            latest = None
        records.append({
            "id": ind["id"],
            "label": ind["label"],
            "unit": ind["unit"],
            "group": ind["group"],
            "value": latest["value"] if latest else None,
            "year": latest["year"] if latest else None,
            "original_source": "World Health Organization, Global Health Observatory",
            "api_url": url,
        })
    return records


def derived_records(indicators: list[dict]) -> list[dict]:
    """Compute configured derived indicators from already-fetched base indicators."""
    byid = {i["id"]: i for i in indicators}
    records = []
    for d in CONFIG.get("derived", []):
        rec = derived.evaluate(d["formula"], byid)
        records.append({
            "id": d["id"], "label": d["label"], "unit": d["unit"], "group": d["group"],
            "value": round(rec["value"], 2) if rec else None,
            "year": rec["year"] if rec else None,
            "original_source": "Computed by the atlas: " + d["formula"],
            "api_url": None,
        })
    return records


def refresh_who(path: Path, session) -> None:
    """Replace a saved country file's WHO GHO entries with the current config, keeping everything else."""
    data = json.loads(path.read_text(encoding="utf-8"))
    who_ids = {i["id"] for i in CONFIG.get("who_gho", [])}
    derived_ids = {d["id"] for d in CONFIG.get("derived", [])}
    base = [i for i in data["indicators"] if i["id"] not in who_ids and i["id"] not in derived_ids]
    base += who_records(data["iso3"], session)
    data["indicators"] = base + derived_records(base)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def refresh_oecd(path: Path, session) -> None:
    """Replace a saved country file's OECD and Eurostat entries with the current config, keeping everything else."""
    data = json.loads(path.read_text(encoding="utf-8"))
    oecd_ids = {i["id"] for i in CONFIG.get("oecd", []) + CONFIG.get("eurostat", [])}
    start = dt.date.today().year - CONFIG["lookback_years"]
    derived_ids = {d["id"] for d in CONFIG.get("derived", [])}
    base = [i for i in data["indicators"] if i["id"] not in oecd_ids and i["id"] not in derived_ids]
    base += oecd_records(data["iso3"], start, session) + eurostat_records(data["iso3"], start, session)
    data["indicators"] = base + derived_records(base)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def fetch_country(iso3: str, session, meta_cache: dict) -> dict:
    end = dt.date.today().year
    start = end - CONFIG["lookback_years"]
    out = {
        "iso3": iso3,
        "retrieved": dt.date.today().isoformat(),
        "provider": "World Bank WDI, WHO Global Health Observatory and OECD Health Statistics APIs",
        "indicators": [],
    }
    for ind in CONFIG["world_bank"]:
        url = series_url(iso3, ind["id"], start, end)
        try:
            latest = latest_value(get_json(url, session))
        except Exception as e:  # one failing series must not cost the whole country
            latest = reference_value(ind["id"], iso3)
            if latest:
                url = latest["api_url"]
                print(f"  {iso3} {ind['id']}: {e}; used the worldwide pull in data/reference.json ({latest['retrieved']})")
            else:
                print(f"  {iso3} {ind['id']}: {e}; recorded as missing")
        if ind["id"] not in meta_cache:
            try:
                meta_cache[ind["id"]] = source_org(get_json(f"{API}/indicator/{ind['id']}?format=json", session))
            except Exception:
                meta_cache[ind["id"]] = None
        out["indicators"].append({
            "id": ind["id"],
            "label": ind["label"],
            "unit": ind["unit"],
            "group": ind["group"],
            "value": latest["value"] if latest else None,
            "year": latest["year"] if latest else None,
            "original_source": meta_cache[ind["id"]],
            "api_url": url,
        })
    out["indicators"] += who_records(iso3, session)
    out["indicators"] += oecd_records(iso3, start, session)
    out["indicators"] += eurostat_records(iso3, start, session)
    out["indicators"] += derived_records(out["indicators"])
    fin = CONFIG.get("oecd_financing")
    if fin:
        mix = financing_mix(oecd_rows(fin["dataflow"], start, session), iso3, fin,
                            min_year=dt.date.today().year - MAX_DATA_AGE_YEARS)
        out["financing_revenue"] = {"source": "OECD Health Statistics, System of Health Accounts: revenues of financing schemes",
                                    "api_url": f"{OECD}/{fin['dataflow']}/all", "note": fin["note"], **(mix or {"year": None})}
    out.update(spending_records(iso3, start, session))
    growth = cost_growth_record(iso3, session)
    if growth:
        out["cost_growth"] = growth
    return out


def main(argv: list[str]) -> int:
    import requests

    session = requests.Session()
    if argv[:1] == ["--growth-only"]:
        for path in sorted(OUT.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            growth = cost_growth_record(data["iso3"], session)
            if growth:
                data["cost_growth"] = growth
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"{path.stem}: cost growth series {'refreshed' if growth else 'not available'}")
        return 0
    if argv[:1] == ["--spending-only"]:
        start = dt.date.today().year - CONFIG["lookback_years"]
        for path in sorted(OUT.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            data.update(spending_records(data["iso3"], start, session))
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"{path.stem}: spending by provider and function refreshed")
        return 0
    if argv[:1] in (["--oecd-only"], ["--stats-only"]):
        for path in sorted(OUT.glob("*.json")):
            refresh_oecd(path, session)
            print(f"{path.stem}: OECD and Eurostat entries refreshed")
        return 0
    if argv[:1] == ["--who-only"]:
        for path in sorted(OUT.glob("*.json")):
            refresh_who(path, session)
            print(f"{path.stem}: WHO GHO entries refreshed")
        return 0
    codes = [c.upper() for c in argv] or all_countries()
    OUT.mkdir(parents=True, exist_ok=True)
    meta_cache: dict = {}
    for iso3 in codes:
        if iso3 in UNSUPPORTED:
            print(f"{iso3}: skipped (not in World Bank data; use national sources)")
            continue
        data = fetch_country(iso3, session, meta_cache)
        (OUT / f"{iso3}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        filled = sum(1 for i in data["indicators"] if i["value"] is not None)
        print(f"{iso3}: {filled}/{len(data['indicators'])} indicators")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
