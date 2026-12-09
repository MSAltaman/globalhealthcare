"""Validate every country profile and topic study against its schema plus integrity rules.

  python scripts/validate.py

Rules beyond the JSON schema:
  - claim ids are unique and match <ISO3>-<section>-<nnn>
  - every claim's source_id exists in the profile's sources
  - every source is used by at least one claim or ranking (warning)
  - tier-4 sources may not be the only support for a claim (error)
  - us_lessons claims must come from tier 1-3 sources
  - claims about current conditions must rest on data from the last
    MAX_DATA_AGE years (data_year, else the source's publication year);
    older data is allowed only on claims marked "historical": true
  - topic studies (data/topics/): the topic is defined in config/topics.json,
    each section is a known country ISO3 or cross_country, claim ids are
    <ISO3 or ALL>-<topic slug>-<nnn>, claims per country and cross-country stay
    within the topic's limits, and the source rules above apply
  - config/topics.json: queue items name defined topics and known countries
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import datetime as dt
import re

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

sys.path.insert(0, str(Path(__file__).resolve().parent))
import topics  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schema" / "country.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
TOPIC_SCHEMA = json.loads((ROOT / "schema" / "topic.schema.json").read_text(encoding="utf-8"))
TOPIC_VALIDATOR = Draft202012Validator(
    TOPIC_SCHEMA, format_checker=FormatChecker(),
    registry=Registry().with_resource(SCHEMA["$id"], Resource.from_contents(SCHEMA)))
MAX_DATA_AGE = 10
MIN_SOURCES = 5  # below this the site shows "limited evidence"


def latest_data_year(claim: dict, source: dict) -> int:
    d = claim.get("data_year")
    years = [int(y) for y in re.findall(r"(?:19|20)\d\d", str(d))] if d is not None else []
    return max(years) if years else source["year"]


def check_profile(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    profile = json.loads(path.read_text(encoding="utf-8"))

    for err in sorted(VALIDATOR.iter_errors(profile), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        errors.append(f"schema {loc}: {err.message}")
    if errors:
        return errors, warnings

    iso3 = profile["iso3"]
    if path.stem != iso3:
        errors.append(f"file name {path.name} does not match iso3 {iso3}")

    sources = {s["id"]: s for s in profile["sources"]}
    used: set[str] = set()
    seen: set[str] = set()

    for section, claims in profile["sections"].items():
        for c in claims:
            cid = c["id"]
            if cid in seen:
                errors.append(f"duplicate claim id {cid}")
            seen.add(cid)
            if not cid.startswith(f"{iso3}-{section}-"):
                errors.append(f"{cid}: id must start with {iso3}-{section}-")
            sid = c["source_id"]
            if sid not in sources:
                errors.append(f"{cid}: unknown source_id {sid}")
                continue
            used.add(sid)
            tier = sources[sid]["tier"]
            if tier == 4:
                errors.append(f"{cid}: tier-4 source {sid} cannot be the sole support")
            if section == "us_lessons" and tier > 3:
                errors.append(f"{cid}: us_lessons needs a tier 1-3 source")
            year = latest_data_year(c, sources[sid])
            if year < dt.date.today().year - MAX_DATA_AGE and not c.get("historical"):
                errors.append(f"{cid}: data from {year} is older than {MAX_DATA_AGE} years; "
                              "find current data, or mark historical if the claim states a past event")

    for r in profile.get("rankings", []):
        if r["source_id"] not in sources:
            errors.append(f"ranking {r['study']}: unknown source_id {r['source_id']}")
        used.add(r["source_id"])

    for sid in sources:
        if sid not in used:
            warnings.append(f"source {sid} is not cited by any claim")

    if len(profile.get("sources", [])) < MIN_SOURCES:
        warnings.append(f"only {len(profile.get('sources', []))} sources; the site marks profiles under "
                        f"{MIN_SOURCES} as limited evidence")
    return errors, warnings


def check_claim_sources(cid: str, claim: dict, sources: dict, errors: list[str], used: set[str]) -> None:
    """Source rules shared by country profiles and topic studies."""
    sid = claim["source_id"]
    if sid not in sources:
        errors.append(f"{cid}: unknown source_id {sid}")
        return
    used.add(sid)
    if sources[sid]["tier"] == 4:
        errors.append(f"{cid}: tier-4 source {sid} cannot be the sole support")
    year = latest_data_year(claim, sources[sid])
    if year < dt.date.today().year - MAX_DATA_AGE and not claim.get("historical"):
        errors.append(f"{cid}: data from {year} is older than {MAX_DATA_AGE} years; "
                      "find current data, or mark historical if the claim states a past event")


def known_countries() -> set[str]:
    cfg = json.loads((ROOT / "config" / "countries.json").read_text(encoding="utf-8"))
    return {cfg["baseline"]["iso3"]} | {c["iso3"] for w in cfg["waves"] for c in w["countries"]}


def check_topic(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    doc = json.loads(path.read_text(encoding="utf-8"))
    for err in sorted(TOPIC_VALIDATOR.iter_errors(doc), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        errors.append(f"schema {loc}: {err.message}")
    if errors:
        return errors, warnings

    spec = topics.config()["topics"].get(doc["id"])
    if spec is None:
        return [f"topic {doc['id']} is not defined in config/topics.json"], warnings
    if path.stem != doc["id"]:
        errors.append(f"file name {path.name} does not match id {doc['id']}")
    countries = known_countries()
    slug = topics.slug(doc["id"])
    sources = {s["id"]: s for s in doc["sources"]}
    used: set[str] = set()
    seen: set[str] = set()
    for key, claims in doc["sections"].items():
        if key != topics.CROSS and key not in countries:
            errors.append(f"section {key} is not a country in config/countries.json")
        prefix = topics.CROSS_PREFIX if key == topics.CROSS else key
        limit = (spec.get("max_cross_country_claims") if key == topics.CROSS
                 else spec.get("max_claims_by_section", {}).get(key, spec.get("max_claims_per_country")))
        if limit and len(claims) > limit:
            errors.append(f"section {key}: {len(claims)} claims, over the topic's limit of {limit}")
        for c in claims:
            cid = c["id"]
            if cid in seen:
                errors.append(f"duplicate claim id {cid}")
            seen.add(cid)
            if not cid.startswith(f"{prefix}-{slug}-"):
                errors.append(f"{cid}: id must start with {prefix}-{slug}-")
            check_claim_sources(cid, c, sources, errors, used)
    for sid in sources:
        if sid not in used:
            warnings.append(f"source {sid} is not cited by any claim")
    if topics.is_investigation(spec):
        report_errors, report_warnings = check_report(ROOT / spec["report"], doc)
        errors += report_errors
        warnings += report_warnings
    return errors, warnings


REPORT_KEYS = ("title", "label", "date", "track", "summary")


def check_report(path: Path, doc: dict) -> tuple[list[str], list[str]]:
    """An investigation's report: front matter, and every [[claim id]] it cites exists and passed both checks."""
    if not path.exists():
        return [], [f"report {path.name} not written yet"]
    errors: list[str] = []
    warnings: list[str] = []
    meta, body = topics.front_matter(path.read_text(encoding="utf-8"))
    for key in REPORT_KEYS:
        if not meta.get(key):
            errors.append(f"report: front matter is missing {key}")
    claims = {c["id"]: c for cs in doc["sections"].values() for c in cs}
    cited = topics.refs(body)
    if not cited:
        errors.append("report cites no claims; every fact must cite an anchored claim as [[claim id]]")
    for cid in cited:
        c = claims.get(cid)
        if c is None:
            errors.append(f"report cites {cid}, which is not in data/topics/{doc['id']}.json")
            continue
        v = c["verification"]
        if "fail" in (v.get("passage_found"), v.get("supports")):
            errors.append(f"report cites {cid}, which failed a check")
        elif (v.get("passage_found"), v.get("supports")) != ("pass", "pass"):
            warnings.append(f"report cites {cid}, which is not verified yet")
    return errors, warnings


def check_topic_queue() -> list[str]:
    cfg = topics.config()
    countries = known_countries()
    errors = []
    ids = set()
    for item in cfg["queue"]:
        if item["id"] in ids:
            errors.append(f"queue: duplicate id {item['id']}")
        ids.add(item["id"])
        if item["topic"] not in cfg["topics"]:
            errors.append(f"queue {item['id']}: topic {item['topic']} is not defined")
        if item["status"] not in ("open", "done"):
            errors.append(f"queue {item['id']}: status must be open or done")
        for c in item["countries"]:
            if c not in countries:
                errors.append(f"queue {item['id']}: {c} is not in config/countries.json")
    return errors


def main() -> int:
    files = sorted((ROOT / "data" / "countries").glob("*.json"))
    topic_files = sorted(topics.TOPICS.glob("*.json"))
    bad = False
    for e in check_topic_queue():
        print(f"config/topics.json: ERROR {e}")
        bad = True
    checks = [(f, check_profile) for f in files] + [(f, check_topic) for f in topic_files]
    for f, check in checks:
        errors, warnings = check(f)
        status = "OK" if not errors else "INVALID"
        print(f"{f.parent.name}/{f.name}: {status}")
        for e in errors:
            print(f"  ERROR {e}")
        for w in warnings:
            print(f"  warn  {w}")
        bad |= bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
