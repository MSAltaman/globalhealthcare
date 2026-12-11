import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_indicators  # noqa: E402
import topics  # noqa: E402
import validate  # noqa: E402

SOURCE = {"id": "oecd-hag-2025", "title": "Health at a Glance 2025", "publisher": "OECD", "tier": 1,
          "year": 2025, "url": "https://www.oecd.org/health/", "accessed": "2026-12-03"}


def claim(cid, data_year=2024):
    return {"id": cid, "statement": "A statement in our own words.", "valence": "weakness",
            "data_year": data_year, "source_id": "oecd-hag-2025", "locator": {"page": 12},
            "verification": {"passage_found": "pending", "supports": "pending"}}


def topic_doc(**sections):
    return {"id": "access-timeliness", "title": "Access and timeliness", "question": "Q?",
            "status": "draft", "updated": "2026-12-03", "sections": sections, "sources": [SOURCE]}


def write(tmp_path, doc):
    p = tmp_path / "access-timeliness.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def test_claim_file_resolves_countries_and_topics():
    assert topics.claim_file("deu").name == "DEU.json"
    assert topics.claim_file("topic:access-timeliness") == topics.TOPICS / "access-timeliness.json"


def test_valid_topic_passes(tmp_path):
    doc = topic_doc(cross_country=[claim("ALL-access_timeliness-001")],
                    USA=[claim("USA-access_timeliness-001")])
    errors, _ = validate.check_topic(write(tmp_path, doc))
    assert errors == []


def test_topic_rejects_bad_ids_unknown_countries_and_limits(tmp_path):
    doc = topic_doc(USA=[claim(f"USA-access_timeliness-00{i}") for i in range(1, 8)],
                    ZZZ=[claim("ZZZ-access_timeliness-001")],
                    DEU=[claim("DEU-access-001"), claim("DEU-access_timeliness-002", data_year=2010)])
    errors, _ = validate.check_topic(write(tmp_path, doc))
    text = "\n".join(errors)
    assert "over the topic's limit of 6" in text
    assert "ZZZ is not a country" in text
    assert "DEU-access-001: id must start with DEU-access_timeliness-" in text
    assert "older than" in text


def test_topic_queue_is_valid_and_covers_every_country_once():
    assert validate.check_topic_queue() == []
    cfg = topics.config()
    for topic in ("access-timeliness", "coverage-decisions"):
        listed = [c for item in cfg["queue"]
                  if item["topic"] == topic and not item.get("follow_up") for c in item["countries"]]
        assert len(listed) == len(set(listed)), topic
        assert set(listed) == validate.known_countries() - {"SGP"} or set(listed) == validate.known_countries(), topic
    first_open = next((i for i in cfg["queue"] if i["status"] == "open"), None)
    assert topics.next_item(cfg) == first_open


def test_eurostat_latest_takes_newest_non_null():
    payload = {"dimension": {"time": {"category": {"index": {"2023": 0, "2024": 1, "2025": 2}}}},
               "value": {"0": 2.1, "1": 1.8}}
    assert fetch_indicators.eurostat_latest(payload) == {"value": 1.8, "year": 2024}
    assert fetch_indicators.eurostat_latest({"error": "x"}) is None


def verified(cid):
    c = claim(cid)
    c["verification"] = {"passage_found": "pass", "supports": "pass"}
    return c


def test_investigation_report_references(tmp_path, monkeypatch):
    report = tmp_path / "report.md"
    cfg = topics.config()
    cfg["topics"]["market-structure"] = dict(cfg["topics"]["market-structure"], report=str(report))
    monkeypatch.setattr(topics, "config", lambda: cfg)
    doc = {"id": "market-structure", "title": "T", "question": "Q?", "status": "draft", "updated": "2026-12-09",
           "sections": {"USA": [verified("USA-market_structure-001"), claim("USA-market_structure-002")]},
           "sources": [SOURCE]}
    p = tmp_path / "market-structure.json"
    p.write_text(json.dumps(doc), encoding="utf-8")

    errors, warnings = validate.check_topic(p)
    assert errors == [] and any("not written yet" in w for w in warnings)

    report.write_text("---\ntitle: T\nlabel: L\ndate: 2026-12-09\ntrack: B\nsummary: S\n---\n"
                      "A fact [[USA-market_structure-001]]. Another [[USA-market_structure-002]]. "
                      "Missing [[USA-market_structure-009]].\n", encoding="utf-8")
    errors, warnings = validate.check_topic(p)
    assert errors == ["report cites USA-market_structure-009, which is not in data/topics/market-structure.json"]
    assert any("USA-market_structure-002, which is not verified yet" in w for w in warnings)


def test_section_limit_override(tmp_path):
    doc = {"id": "market-structure", "title": "T", "question": "Q?", "status": "draft", "updated": "2026-12-09",
           "sections": {"USA": [claim(f"USA-market_structure-0{i:02d}") for i in range(1, 22)]},
           "sources": [SOURCE]}
    p = tmp_path / "market-structure.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    errors, _ = validate.check_topic(p)
    assert any("over the topic's limit of 20" in e for e in errors)


def test_relocate_finds_a_moved_passage_and_rejects_a_changed_one():
    import sourcetext
    text = "Header v1. " + "filler " * 200 + "The waiting-time guarantee is ninety days for planned surgery in this country." + " tail" * 50
    passage = "The waiting-time guarantee is ninety days for planned surgery in this country."
    a = sourcetext.locate(text, passage)
    shifted = "A longer header, version two. " + text[len("Header v1. "):]
    assert not sourcetext.check(shifted, a["char_start"], a["char_end"], a["passage_sha256"])
    length = a["char_end"] - a["char_start"]
    new = sourcetext.relocate(shifted, length, a["passage_sha256"], a["head_sha256"], a["head_len"])
    assert shifted[new:new + length] == passage
    # an anchor made before head fingerprints existed is found near its old offset
    assert sourcetext.relocate(shifted, length, a["passage_sha256"], near=a["char_start"]) == new
    changed = shifted.replace("ninety", "sixty")
    assert sourcetext.relocate(changed, length, a["passage_sha256"], a["head_sha256"], a["head_len"]) is None


def test_front_matter_strips_yaml_quotes():
    import topics
    meta, body = topics.front_matter('---\ntitle: Plain\nsummary: "Quoted: with a colon"\ntrack: \'Track B\'\n---\nBody\n')
    assert meta == {"title": "Plain", "summary": "Quoted: with a colon", "track": "Track B"}
    assert body == "Body\n"
