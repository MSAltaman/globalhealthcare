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
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COUNTRIES = ROOT / "data" / "countries"
TOPICS = ROOT / "data" / "topics"
CONFIG = ROOT / "config" / "topics.json"
CROSS = "cross_country"
CROSS_PREFIX = "ALL"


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
