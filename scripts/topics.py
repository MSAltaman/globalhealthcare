"""Topic studies: findings on one topic across many countries (data/topics/<id>.json).

Shared helpers for the scripts that work on both kinds of claim file:

  - a country profile, named by its ISO3 code, e.g. DEU
  - a topic study, named topic:<id>, e.g. topic:access-timeliness

Topic files use the country schema's claim and source definitions, so anchor.py,
verify_claims.py and the support review work the same way on both. Claim ids in a
topic are <ISO3>-<topic id with _ for ->-<nnn>, or ALL-<...>-<nnn> for the
cross_country section.

  python scripts/topics.py new access-timeliness   # create the topic file from config/topics.json
  python scripts/topics.py next                    # print the first open queue item (JSON)

A topic with "kind": "investigation" (a Track A or B investigation) also has a
report, a Markdown file in docs/research/, that cites its anchored claims as
[[claim id]]. validate.py checks the references and build_site_data.py turns
them into numbered source links with an evidence list.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COUNTRIES = ROOT / "data" / "countries"
TOPICS = ROOT / "data" / "topics"
CONFIG = ROOT / "config" / "topics.json"
CROSS = "cross_country"
CROSS_PREFIX = "ALL"
REF = re.compile(r"\[\[([A-Z]{3}-[a-z0-9_]+-\d{3})\]\]")


def is_investigation(spec: dict) -> bool:
    return spec.get("kind") == "investigation"


def refs(text: str) -> list[str]:
    """Claim ids cited in a report as [[ID]], in order of first use."""
    seen: list[str] = []
    for cid in REF.findall(text):
        if cid not in seen:
            seen.append(cid)
    return seen


def front_matter(text: str) -> tuple[dict, str]:
    """(metadata, body) of a Markdown report with a --- front matter block."""
    meta: dict[str, str] = {}
    if text.startswith("---\n") and "\n---\n" in text[4:]:
        head, text = text[4:].split("\n---\n", 1)
        for line in head.splitlines():
            key, _, value = line.partition(":")
            if key.strip():
                value = value.strip()
                # A YAML-quoted value ("..." or '...') is shown without its quotes.
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                meta[key.strip()] = value
    return meta, text


def claims_by_id() -> dict[str, tuple[dict, dict]]:
    """Every topic claim by id, with its source record: {id: (claim, source)}."""
    out = {}
    for f in sorted(TOPICS.glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        sources = {s["id"]: s for s in doc.get("sources", [])}
        for claims in doc.get("sections", {}).values():
            for c in claims:
                out[c["id"]] = (c, sources.get(c.get("source_id"), {}))
    return out


def claim_file(target: str) -> Path:
    """Path of the claim file for an ISO3 code or 'topic:<id>'."""
    if target.lower().startswith("topic:"):
        return TOPICS / f"{target.split(':', 1)[1]}.json"
    return COUNTRIES / f"{target.upper()}.json"


def slug(topic_id: str) -> str:
    return topic_id.replace("-", "_")


def config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def next_item(cfg: dict | None = None) -> dict | None:
    cfg = cfg or config()
    return next((i for i in cfg["queue"] if i["status"] == "open"), None)


def new_topic(topic_id: str) -> Path:
    spec = config()["topics"][topic_id]
    path = TOPICS / f"{topic_id}.json"
    if path.exists():
        raise SystemExit(f"{path} already exists.")
    TOPICS.mkdir(parents=True, exist_ok=True)
    doc = {
        "id": topic_id, "title": spec["title"], "question": spec["question"],
        "blueprint_part": spec.get("blueprint_part"), "status": "draft",
        "updated": dt.date.today().isoformat(), "indicators": spec.get("indicators", []),
        "sections": {CROSS: []}, "sources": [], "changelog": [],
    }
    if doc["blueprint_part"] is None:
        del doc["blueprint_part"]
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def main(argv: list[str]) -> int:
    if argv[:1] == ["new"] and len(argv) == 2:
        print(f"Created {new_topic(argv[1]).relative_to(ROOT)}")
        return 0
    if argv[:1] == ["next"]:
        print(json.dumps(next_item(), indent=2))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
