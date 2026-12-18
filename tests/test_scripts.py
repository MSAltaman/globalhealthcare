import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_indicators  # noqa: E402
import sourcetext  # noqa: E402
import verify_claims  # noqa: E402

SAMPLE = """<html><head><script>x()</script></head><body>
<p>The statutory system covers roughly 90 per­cent of the popu-
lation through competing sickness funds.</p><p>Co‑payments are capped at 2% of income.</p>
</body></html>"""


def test_normalize_handles_html_quirks():
    text = sourcetext.normalize(sourcetext.extract_text(SAMPLE.encode(), "text/html", "x.html"))
    assert "x()" not in text
    assert "90 percent of the population" in text
    assert "  " not in text


def test_locate_and_check_roundtrip():
    text = sourcetext.normalize(sourcetext.extract_text(SAMPLE.encode(), "text/html", "x.html"))
    anchor = sourcetext.locate(text, "covers roughly 90 percent of the population")
    assert sourcetext.check(text, anchor["char_start"], anchor["char_end"], anchor["passage_sha256"])
    changed = text.replace("90", "80")
    assert not sourcetext.check(changed, anchor["char_start"], anchor["char_end"], anchor["passage_sha256"])


def test_locate_rejects_absent_and_short():
    text = sourcetext.normalize("Some source text that is long enough to search through.")
    for bad in ("not in the source at all, really", "short"):
        try:
            sourcetext.locate(text, bad)
            raise AssertionError("expected ValueError")
        except ValueError:
            pass


def test_world_bank_latest_value_skips_nulls():
    payload = [
        {"page": 1, "pages": 1, "per_page": 100, "total": 3},
        [
            {"date": "2024", "value": None},
            {"date": "2023", "value": 12.3},
            {"date": "2021", "value": 11.9},
        ],
    ]
    assert fetch_indicators.latest_value(payload) == {"value": 12.3, "year": 2023}
    assert fetch_indicators.latest_value([{"message": "error"}]) is None


def test_verify_profile_rolls_up_status(tmp_path, monkeypatch):
    text = sourcetext.normalize("Every resident must hold health insurance under federal law since 2009.")
    anchor = sourcetext.locate(text, "Every resident must hold health insurance")
    monkeypatch.setattr(sourcetext, "load", lambda sid: text)
    claim = {
        "id": "DEU-overview-001",
        "statement": "Health insurance has been mandatory for all residents since 2009.",
        "source_id": "src",
        "locator": {"section": "1", **anchor},
        "verification": {"passage_found": "pending", "supports": "pass"},
    }
    profile = {"status": "draft", "sources": [{"id": "src", "url": "https://example.org"}],
               "sections": {"overview": [claim]}}
    counts = verify_claims.verify_profile(profile, fetch_missing=False, today="2026-11-08")
    assert counts["pass"] == 1
    assert profile["status"] == "verified"


def test_copied_run_detects_verbatim_statements():
    src = sourcetext.normalize("The statutory system covers roughly ninety percent of the population through many competing sickness funds across the country today.")
    copied = "The statutory system covers roughly ninety percent of the population through many competing sickness funds."
    own = "About nine in ten residents are insured through one of many competing public sickness funds."
    assert verify_claims.copied_run(copied, src) is not None
    assert verify_claims.copied_run(own, src) is None


def test_gho_latest_uses_whole_population_rows():
    payload = {"value": [
        {"TimeDim": 2021, "NumericValue": 5.0, "Dim1": "RESIDENCEAREATYPE_URB"},
        {"TimeDim": 2019, "NumericValue": 4.0, "Dim1": "RESIDENCEAREATYPE_TOTL"},
        {"TimeDim": 2020, "NumericValue": None, "Dim1": None},
    ]}
    assert fetch_indicators.gho_latest(payload) == {"value": 4.0, "year": 2019}


def test_gho_latest_skips_future_projections_and_filters_dim2():
    payload = {"value": [
        {"TimeDim": 2030, "NumericValue": 14.0, "Dim1": "SEX_BTSX", "Dim2": "AGEGROUP_YEARS18-PLUS"},
        {"TimeDim": 2024, "NumericValue": 41.0, "Dim1": "SEX_BTSX", "Dim2": "AGEGROUP_YEARS18-PLUS"},
        {"TimeDim": 2024, "NumericValue": 21.0, "Dim1": "SEX_BTSX", "Dim2": "AGEGROUP_YEARS05-19"},
    ]}
    assert fetch_indicators.gho_latest(payload, dim2="AGEGROUP_YEARS18-PLUS", max_year=2026) == {"value": 41.0, "year": 2024}
    assert fetch_indicators.gho_latest(payload, max_year=2026) == {"value": 41.0, "year": 2024}


def test_oecd_latest_applies_filters_and_takes_newest():
    rows = [
        {"REF_AREA": "USA", "TIME_PERIOD": "2022", "OBS_VALUE": "90.1", "Sex": "Total"},
        {"REF_AREA": "USA", "TIME_PERIOD": "2024", "OBS_VALUE": "91.8", "Sex": "Total"},
        {"REF_AREA": "USA", "TIME_PERIOD": "2025", "OBS_VALUE": "50.0", "Sex": "Male"},
        {"REF_AREA": "CAN", "TIME_PERIOD": "2025", "OBS_VALUE": "100", "Sex": "Total"},
    ]
    assert fetch_indicators.oecd_latest(rows, "USA", {"Sex": "Total"}) == {"value": 91.8, "year": 2024}
    assert fetch_indicators.oecd_latest(rows, "MEX", {"Sex": "Total"}) is None


import score  # noqa: E402


def test_normalise_orients_and_rescales():
    out = score.normalise({"A": 10, "B": 20, "C": 30}, "lower", log=False)
    assert out == {"A": 100.0, "B": 50.0, "C": 0.0}


def test_compute_drops_stale_data_and_ranks(monkeypatch):
    import datetime as dt
    cfg = {"max_data_age_years": 10, "min_indicator_share_per_domain": 0.5, "min_domains_for_overall": 1,
           "sensitivity": {"samples": 50, "seed": 1},
           "domains": [{"id": "d", "label": "D", "weight": 1, "question": "?",
                        "indicators": [{"id": "x", "better": "higher"}]}]}
    monkeypatch.setattr(score, "CFG", cfg)
    data = {"A": {"x": {"value": 5, "year": 2024}}, "B": {"x": {"value": 9, "year": 2024}},
            "C": {"x": {"value": 99, "year": 2001}}}
    res = score.compute(data, ["A", "B", "C"], today=dt.date(2026, 1, 1))
    ranks = {r["iso3"]: r["rank"] for r in res["rows"]}
    assert ranks == {"B": 1, "A": 2, "C": None}


def test_latest_data_year_prefers_data_year_range_end():
    import validate
    assert validate.latest_data_year({"data_year": "2013-2016"}, {"year": 2019}) == 2016
    assert validate.latest_data_year({}, {"year": 2009}) == 2009


def test_world_goalposts_and_natural_scale():
    pool = list(range(1, 101))  # 1..100
    worst, best = score.goalposts(pool, "lower", log=False)
    assert round(worst, 2) == 95.05 and round(best, 2) == 5.95
    assert score.score_value(5.0, "world", "lower", False, (worst, best)) == 100.0
    assert score.score_value(50.0, "world", "lower", False, (worst, best)) > 45
    assert score.score_value(80.2, "natural", "higher", False, None) == 80.2


def test_financing_mix_segments_sum_to_total():
    spec = json.loads((ROOT / "config" / "indicators.json").read_text(encoding="utf-8"))["oecd_financing"]
    base = {"REF_AREA": "USA", "FINANCING_SCHEME": "_T", "UNIT_MEASURE": "PT_B1GQ", "TIME_PERIOD": "2024"}
    vals = {"_T": 17.2, "FS1": 7.18, "FS3": 1.952, "FS31": 0.646, "FS32": 0.752, "FS33": 0.086,
            "FS4": 5.171, "FS41": 1.599, "FS42": 3.572, "FS5": 0.189, "FS6": 2.711, "FS61": 1.9}
    rows = [{**base, "FINANCING_SCHEME_REV": k, "OBS_VALUE": str(v)} for k, v in vals.items()]
    rows.append({**base, "TIME_PERIOD": "2023", "FINANCING_SCHEME_REV": "_T", "OBS_VALUE": "16"})
    mix = fetch_indicators.financing_mix(rows, "USA", spec)
    seg = {s["id"]: s["pct_gdp"] for s in mix["segments"]}
    assert mix["year"] == 2024
    assert abs(sum(seg.values()) - 17.203) < 0.01
    assert round(seg["payroll_other"], 3) == 0.468 and round(seg["other"], 3) == 0.811
    assert fetch_indicators.financing_mix(rows, "FRA", spec) is None


def test_financing_mix_unsplit_and_stale():
    spec = json.loads((ROOT / "config" / "indicators.json").read_text(encoding="utf-8"))["oecd_financing"]
    base = {"REF_AREA": "JPN", "FINANCING_SCHEME": "_T", "UNIT_MEASURE": "PT_B1GQ", "TIME_PERIOD": "2024"}
    vals = {"_T": 10.447, "FS1": 3.966, "FS3": 4.936, "FS31": 3.148, "FS32": 1.788, "FS5": 0.209, "FS6": 1.336}
    rows = [{**base, "FINANCING_SCHEME_REV": k, "OBS_VALUE": str(v)} for k, v in vals.items()]
    seg = {s["id"]: s["pct_gdp"] for s in fetch_indicators.financing_mix(rows, "JPN", spec)["segments"]}
    assert seg["private_unsplit"] == 1.336 and seg["other"] == 0 and seg["households"] == 0
    assert abs(sum(seg.values()) - 10.447) < 0.01
    assert fetch_indicators.financing_mix(rows, "JPN", spec, min_year=2025) is None


def test_reference_fallback(monkeypatch):
    monkeypatch.setattr(fetch_indicators, "_reference", {"retrieved": "2026-11-10", "indicators": {
        "X": {"values": {"NOR": {"value": 13.7, "year": 2023}}}}})
    rec = fetch_indicators.reference_value("X", "NOR")
    assert rec["value"] == 13.7 and rec["year"] == 2023 and "country/all/indicator/X" in rec["api_url"]
    assert fetch_indicators.reference_value("X", "SWE") is None


def test_derived_formula_and_missing_inputs():
    import derived
    recs = {"A": {"value": 2000, "year": 2023}, "B": {"value": 10, "year": 2024}, "C": {"value": 50000, "year": 2024}}
    out = derived.evaluate("A * B / C", recs)
    assert round(out["value"], 3) == 0.4 and out["year"] == 2023
    assert derived.evaluate("A * D / C", recs) is None
    assert derived.inputs("SH.XPD.CHEX.PP.CD * SH.XPD.OOPC.CH.ZS / 100") == ["SH.XPD.CHEX.PP.CD", "SH.XPD.OOPC.CH.ZS"]


def test_indicator_info_benchmarks_reproduce_scores():
    """The 0 and 100 points written for the site give back the scores compute() makes."""
    ref = {"X": {"source": "test", "values": {f"C{i}": {"value": float(i)} for i in range(1, 101)}}}
    cfg = {**score.CFG, "domains": [{"id": "d", "label": "D", "weight": 1, "question": "?",
           "indicators": [{"id": "X", "better": "lower", "scale": "world", "log": True}]}]}
    old = score.CFG
    score.CFG = cfg
    try:
        info = score.indicator_info(ref)["d"][0]
    finally:
        score.CFG = old
    assert info["benchmark_countries"] == 100
    zero, hundred = info["zero_at"], info["hundred_at"]
    assert zero > hundred  # lower is better: 0 sits at the high value
    posts = score.goalposts([float(i) for i in range(1, 101)], "lower", True)
    assert abs(score.score_value(zero, "world", "lower", True, posts) - 0) < 0.01
    assert abs(score.score_value(hundred, "world", "lower", True, posts) - 100) < 0.01


def test_spending_breakdown_rest_and_residual():
    """Children are split out of their parent, the rest of the parent stays in a rest_of
    segment, and whatever is left of the total goes to the residual segment."""
    import fetch_indicators as fi
    spec = {"dim": "PROVIDER", "segments": [
        {"id": "hosp", "label": "H", "codes": ["HP1"]},
        {"id": "prac", "label": "P", "codes": ["HP31"]},
        {"id": "out_rest", "label": "O", "rest_of": "HP3", "children": ["HP31"]},
        {"id": "adm_priv", "label": "A", "codes": ["HP73"]},
        {"id": "adm_rest", "label": "R", "rest_of": "HP7", "children": ["HP73"]},
        {"id": "other", "label": "X", "codes": ["HP8"], "residual": True},
    ]}
    def row(code, v, unit="PT_EXP_HLTH", year="2023", price="_Z"):
        return {"REF_AREA": "AAA", "PROVIDER": code, "OBS_VALUE": str(v), "UNIT_MEASURE": unit,
                "TIME_PERIOD": year, "PRICE_BASE": price}
    rows = [row("_T", 100), row("HP1", 40), row("HP3", 30), row("HP31", 20), row("HP7", 10), row("HP8", 5),
            row("_T", 1000, "USD_PPP_PS", price="V"), row("HP1", 400, "USD_PPP_PS", price="V"),
            row("_T", 999, "USD_PPP_PS", price="Q"), row("_T", 100, year="2010")]
    out = fi.spending_breakdown(rows, "AAA", spec, min_year=2015)
    seg = {s["id"]: s for s in out["segments"]}
    assert out["year"] == 2023 and out["total_usd_per_person"] == 1000
    assert (seg["hosp"]["pct"], seg["prac"]["pct"], seg["out_rest"]["pct"]) == (40, 20, 10)
    assert (seg["adm_priv"]["pct"], seg["adm_rest"]["pct"]) == (0, 10)  # HP7 not split by payer
    assert seg["other"]["pct"] == 20  # HP8 plus the 15 points not reported in any category
    assert round(sum(s["pct"] for s in out["segments"]), 6) == 100
    assert seg["hosp"]["usd_per_person"] == 400 and seg["other"]["usd_per_person"] == 600


def test_uhc_years_rest_on_verified_claims():
    """Each adoption year on the Cost growth page comes from a verified profile claim that states it."""
    cfg = json.loads((ROOT / "config" / "uhc_years.json").read_text(encoding="utf-8"))
    for iso3, e in cfg["countries"].items():
        doc = (ROOT / "data" / "topics" / f"{e['topic']}.json") if e.get("topic") else (ROOT / "data" / "countries" / f"{iso3}.json")
        profile = json.loads(doc.read_text(encoding="utf-8"))
        claims = {c["id"]: c for cs in profile["sections"].values() for c in cs}
        c = claims.get(e["claim"])
        assert c, f"{iso3}: claim {e['claim']} not found"
        assert c["verification"]["passage_found"] == "pass" and c["verification"]["supports"] == "pass", f"{iso3}: {e['claim']} not verified"
        assert str(e["year"]) in c["statement"], f"{iso3}: {e['year']} not in {e['claim']}"


def test_research_highlights_rest_on_verified_claims():
    """Each headline figure on the US options page names a verified claim that contains it."""
    plan = json.loads((ROOT / "config" / "research_plan.json").read_text(encoding="utf-8"))
    for step in plan["track_b"]:
        for h in step.get("highlights", []):
            if "claim" not in h:
                continue
            doc = json.loads((ROOT / "data" / "topics" / f"{h['topic']}.json").read_text(encoding="utf-8"))
            c = {c["id"]: c for cs in doc["sections"].values() for c in cs}.get(h["claim"])
            assert c, f"{h['claim']} not found"
            assert c["verification"]["passage_found"] == "pass" and c["verification"]["supports"] == "pass", h["claim"]
            parts = h.get("arithmetic") or [h["value"].lstrip("~$").rstrip("B")]  # atlas arithmetic: each input must be in the claim
            for part in parts:
                assert part in c["statement"], f"{part} not in {h['claim']}"


def test_research_charts_rest_on_verified_claims():
    """Each bar in a report chart is a verified claim containing its figure, a pulled indicator, or the reference line."""
    plan = json.loads((ROOT / "config" / "research_plan.json").read_text(encoding="utf-8"))
    for step in plan["track_b"]:
        for row in step.get("chart", {}).get("rows", []):
            if row.get("reference"):
                continue
            if "indicator" in row:
                ind = json.loads((ROOT / "data" / "indicators" / f"{row['indicator']['iso3']}.json").read_text(encoding="utf-8"))
                assert any(i["id"] == row["indicator"]["id"] and i["value"] is not None for i in ind["indicators"]), row
                continue
            doc = json.loads((ROOT / "data" / "topics" / f"{row['topic']}.json").read_text(encoding="utf-8"))
            c = {c["id"]: c for cs in doc["sections"].values() for c in cs}.get(row["claim"])
            assert c and c["verification"]["passage_found"] == "pass" and c["verification"]["supports"] == "pass", row
            check = row.get("check") or row.get("display", "").replace("about ", "") or f"{row['value']:g}"
            if "value" in row and not row.get("check") and not row.get("display"):
                check = f"{row['value']:g}" if row["value"] != int(row["value"]) else f"{int(row['value'])}"
            assert check in c["statement"], f"{check} not in {row['claim']}"


def _pins(path):
    pins = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            assert "==" in line, f"{path.name}: unpinned requirement {line!r}"
            name, ver = line.split("==")
            pins[name.lower()] = ver
    return pins


def test_requirements_pinned_and_identical_everywhere():
    """Anchors fingerprint extracted text, so every environment must extract with the same versions."""
    root = _pins(ROOT / "requirements.txt")
    agent = _pins(ROOT / "agent" / "requirements.txt")
    for name in ("pypdf", "beautifulsoup4"):
        assert name in root
    for name, ver in root.items():
        assert agent.get(name) == ver, f"agent/requirements.txt pins {name} {agent.get(name)}, root pins {ver}"
    assert "pip install -r requirements.txt" in (ROOT / ".github" / "workflows" / "site.yml").read_text(encoding="utf-8")


def test_cached_source_records_extractor(tmp_path, monkeypatch):
    import sourcetext
    monkeypatch.setattr(sourcetext, "CACHE", tmp_path)
    f = tmp_path / "page.html"
    f.write_text("<html><body><p>Health spending rose by four percent in the year under review.</p></body></html>", encoding="utf-8")
    sourcetext.cache_file("demo", str(f))
    assert sourcetext.load("demo").strip().startswith("Health spending")
    assert sourcetext.extracted_with("demo").startswith("beautifulsoup4 ")


def test_sourcetext_fts5_search_and_locate(tmp_path, monkeypatch):
    import sourcetext
    monkeypatch.setattr(sourcetext, "CACHE", tmp_path)
    doc = (
        "[[page 1]] General introduction on health financing across peer countries. "
        + ("Filler sentence about routine administrative rules. " * 20)
        + "[[page 2]] Oregon capped commercial hospital payments at 200 percent of Medicare with no harm to hospital margins. "
        + ("Additional closing notes on methodology and definitions. " * 15)
    )
    txt = tmp_path / "report.txt"
    txt.write_text(doc, encoding="utf-8")
    sourcetext.cache_file("demo_fts", str(txt))
    hits = sourcetext.search("demo_fts", "Oregon hospital 200 percent Medicare", limit=3)
    assert hits, "expected FTS5 hit"
    top = hits[0]
    assert top["page"] == 2
    full = sourcetext.load("demo_fts")
    assert full[top["char_start"]:top["char_end"]] == top["snippet"]
    loc = sourcetext.locate(full, "Oregon capped commercial hospital payments at 200 percent of Medicare")
    assert sourcetext.check(full, loc["char_start"], loc["char_end"], loc["passage_sha256"])


def test_gemini_runner_cost_and_veer_digest():
    sys.path.insert(0, str(ROOT / "agent"))
    import gemini_runner as gr  # noqa: E402
    cost = gr.estimate_cost_usd({
        "gemini-3.1-flash-lite": {"inputTokens": 100_000, "outputTokens": 10_000},
        "gemini-3.8-flash": {"inputTokens": 200_000, "outputTokens": 40_000},
        "gemini-3.1-pro": {"inputTokens": 50_000, "outputTokens": 10_000},
    })
    assert 0.50 < cost < 0.75
    body = gr.format_veer_check_pr(
        task={"kind": "investigation", "item": {"id": "trackb-07"}},
        summary="Drafted 12 workforce claims.",
        claims_added=12,
        cold_failed=1,
        blocked_sources=[{"source_id": "cbo-2026", "url": "https://www.cbo.gov/example.pdf"}],
        veer_notes=["Workforce shortages may extend Track B #9 transition timeline."],
        cost_usd=cost,
        mtd_usd=2.15,
        monthly_cap=15.0,
    )
    assert "## Veer Check" in body and "cbo-2026" in body and "$15.00" in body


def test_gemini_runner_persist_topic_claims(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "agent"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import gemini_runner as gr  # noqa: E402
    import sourcetext  # noqa: E402
    import topics  # noqa: E402

    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "topics").mkdir(parents=True)
    cfg = {
        "topics": {
            "demo-topic": {
                "kind": "topic",
                "title": "Demo topic",
                "question": "Demo question?",
                "blueprint_part": 8,
                "indicators": [],
                "max_claims_per_country": 4,
                "max_claims_by_section": {"USA": 10},
                "max_cross_country_claims": 4,
            }
        },
        "queue": [],
    }
    (tmp_path / "config" / "topics.json").write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(topics, "ROOT", tmp_path)
    monkeypatch.setattr(topics, "CONFIG", tmp_path / "config" / "topics.json")
    monkeypatch.setattr(topics, "TOPICS", tmp_path / "data" / "topics")
    monkeypatch.setattr(sourcetext, "CACHE", tmp_path / ".cache")
    (tmp_path / ".cache").mkdir()
    src_file = tmp_path / "paper.txt"
    src_file.write_text("Expanding primary care reduced preventable hospitalizations across adult workers by 14 percent in 2024.", encoding="utf-8")
    sourcetext.cache_file("pmc-999", str(src_file))
    full = sourcetext.load("pmc-999")
    loc = sourcetext.locate(full, "Expanding primary care reduced preventable hospitalizations across adult workers by 14 percent in 2024.")

    task = {
        "kind": "topic",
        "item": {"id": "demo-1", "topic": "demo-topic"},
        "spec": cfg["topics"]["demo-topic"],
        "countries": ["USA"],
    }
    indexed = [{"source_id": "pmc-999", "title": "Primary Care Study", "journal": "J Test", "year": "2024", "url": "https://example.org/999"}]
    verified = [{
        "section": "USA",
        "statement": "Preventable adult hospitalizations fell 14% after primary-care expansion in 2024.",
        "valence": "strength",
        "data_year": 2024,
        "source_id": "pmc-999",
        "locator": loc,
    }]
    out_path, added = gr.persist_topic_claims(tmp_path, task, indexed, verified, "gemini-3.1-pro", today="2026-12-16")
    assert added == ["USA-demo_topic-001"]
    doc = json.loads(out_path.read_text(encoding="utf-8"))
    assert doc["status"] == "verified"
    assert doc["sections"]["USA"][0]["locator"]["passage_sha256"] == loc["passage_sha256"]
    assert doc["sources"][0]["id"] == "pmc-999"


def test_gemini_runner_epmc_urls_and_fallbacks(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "agent"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import gemini_runner as gr  # noqa: E402
    import sourcetext  # noqa: E402

    class FakeResp:
        def __init__(self, payload):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    seen_headers = {}

    def fake_urlopen(req, timeout=20):
        seen_headers.update(dict(req.header_items()))
        return FakeResp({
            "resultList": {
                "result": [
                    {"pmcid": "PMC1234567", "title": "Economic Return of Health", "pubYear": "2024", "journalTitle": "Lancet", "doi": "10.1000/test"}
                ]
            }
        })

    monkeypatch.setattr(gr.urllib.request, "urlopen", fake_urlopen)
    logs = []
    hits = gr.search_europe_pmc("health coverage productivity OPEN_ACCESS:Y", log_fn=lambda s, m, **k: logs.append((s, m, k)))
    assert "User-agent" in seen_headers
    assert len(hits) == 1
    assert hits[0]["text_url"] == "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1234567/fullTextXML"
    assert "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=1234567" in hits[0]["fallback_urls"]

    fb = gr._fallback_epmc_queries({"spec": {"title": "Economic return of health", "find": ["labor supply", "GDP"], "question": "How does health affect GDP?"}})
    assert fb and all("OPEN_ACCESS:Y" in q for q in fb)

    monkeypatch.setattr(sourcetext, "CACHE", tmp_path / ".cache")
    (tmp_path / ".cache").mkdir()
    attempts = []

    def fake_fetch(sid, url):
        attempts.append(url)
        if "fullTextXML" in url:
            return "<eFetchResult><ERROR>not available</ERROR></eFetchResult>"
        txt = "Population health investment increases labor force participation and moderates acute hospital congestion. " * 6
        (tmp_path / ".cache" / f"{sid}.txt").write_text(txt, encoding="utf-8")
        return txt

    monkeypatch.setattr(sourcetext, "fetch", fake_fetch)
    ok, used_url, err = gr._fetch_candidate_source(sourcetext, "pmc-1234567", hits[0], lambda s, m, **k: logs.append((s, m, k)))
    assert ok and err == ""
    assert "efetch.fcgi" in used_url
    assert len(attempts) == 2

    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / "topics.json").write_text(json.dumps({"queue": [{"id": "trackb-10", "status": "open"}], "topics": {}}), encoding="utf-8")
    gr.mark_topic_queue_done(tmp_path, "trackb-10", "atlas/topic-trackb-10")
    updated = json.loads((cfg_dir / "topics.json").read_text(encoding="utf-8"))
    assert updated["queue"][0]["status"] == "done"
    assert updated["queue"][0]["branch"] == "atlas/topic-trackb-10"


def test_sourcetext_fetch_does_not_double_launch_playwright(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import requests  # noqa: E402
    import sourcetext  # noqa: E402

    monkeypatch.setattr(sourcetext, "CACHE", tmp_path / ".cache")
    monkeypatch.delenv("SOURCE_CACHE_BUCKET", raising=False)

    class FakeHttpResp:
        status_code = 429
        content = b"rate limited"
        headers = {"content-type": "text/plain"}

        def raise_for_status(self):
            raise requests.HTTPError("429 Too Many Requests", response=self)

    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeHttpResp())
    pw_calls = []

    def fake_pw(url, timeout=60):
        pw_calls.append(url)
        return None

    monkeypatch.setattr(sourcetext, "_fetch_with_playwright", fake_pw)
    try:
        sourcetext.fetch("pmc-test-429", "https://example.org/429")
        assert False, "expected HTTPError"
    except requests.HTTPError:
        pass
    assert pw_calls == ["https://example.org/429"]


def test_gemini_runner_ncbi_pmc_fallback(monkeypatch):
    sys.path.insert(0, str(ROOT / "agent"))
    import gemini_runner as gr  # noqa: E402

    class FakeResp:
        def __init__(self, payload):
            self._data = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    urls_seen = []

    def fake_urlopen(req, timeout=20):
        urls_seen.append(req.full_url)
        if "esearch.fcgi" in req.full_url:
            return FakeResp({"esearchresult": {"idlist": ["13873115"]}})
        return FakeResp({
            "result": {
                "uids": ["13873115"],
                "13873115": {
                    "uid": "13873115",
                    "pubdate": "2026",
                    "fulljournalname": "Health Policy Test",
                    "title": "Population Health Economic Return",
                    "articleids": [{"idtype": "doi", "value": "10.1000/test-oa"}],
                },
            }
        })

    monkeypatch.setattr(gr.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(gr.time, "sleep", lambda *_: None)
    hits = gr.search_ncbi_pmc("(universal health coverage) AND OPEN_ACCESS:Y", max_results=4)
    assert len(hits) == 1
    assert hits[0]["source_id"] == "pmc-13873115"
    assert hits[0]["text_url"] == "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=13873115"
    assert hits[0]["fallback_urls"][0] == "https://pmc.ncbi.nlm.nih.gov/articles/PMC13873115/"
    assert "OPEN_ACCESS" not in urls_seen[0] and "open+access" in urls_seen[0]


def test_gemini_runner_cached_sources_and_dedup_persist(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "agent"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import gemini_runner as gr  # noqa: E402
    import sourcetext  # noqa: E402
    import topics  # noqa: E402

    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "topics").mkdir(parents=True)
    (tmp_path / "data" / "countries").mkdir(parents=True)
    cfg = {
        "topics": {
            "demo-topic": {
                "kind": "topic",
                "title": "Demo",
                "question": "Demo?",
                "blueprint_part": 8,
                "indicators": [],
                "max_claims_per_country": 4,
                "max_claims_by_section": {"USA": 10},
                "max_cross_country_claims": 4,
            }
        },
        "queue": [],
    }
    (tmp_path / "config" / "topics.json").write_text(json.dumps(cfg), encoding="utf-8")
    (tmp_path / "data" / "topics" / "prior.json").write_text(json.dumps({
        "sources": [{
            "id": "cbo-demo-2022",
            "title": "CBO Single-Payer Testimony",
            "publisher": "Congressional Budget Office",
            "tier": 1,
            "type": "government",
            "year": 2022,
            "url": "https://example.gov/cbo",
        }]
    }), encoding="utf-8")
    monkeypatch.setattr(topics, "ROOT", tmp_path)
    monkeypatch.setattr(topics, "CONFIG", tmp_path / "config" / "topics.json")
    monkeypatch.setattr(topics, "TOPICS", tmp_path / "data" / "topics")
    monkeypatch.setattr(sourcetext, "CACHE", tmp_path / ".cache")
    (tmp_path / ".cache").mkdir()

    # Create >= 2 distinct chunks while keeping the target quote unique.
    p = tmp_path / "cbo.txt"
    chunk1 = "Universal coverage eliminates job lock across working-age adults while expanding outpatient labor supply. " + ("Background macroeconomic context on health financing. " * 20)
    chunk2 = "Preventable hospitalizations drop when primary care access removes financial barriers to chronic management. " + ("Additional statistical methodology notes. " * 20)
    p.write_text(chunk1 + chunk2, encoding="utf-8")
    sourcetext.cache_file("cbo-demo-2022", str(p))

    known = gr._load_known_sources(tmp_path)
    cached = gr._cached_relevant_sources(
        tmp_path, sourcetext, ["job lock labor supply", "preventable hospitalizations"], known, set(), max_sources=2
    )
    assert len(cached) == 1
    assert cached[0]["source_id"] == "cbo-demo-2022" and cached[0]["tier"] == 1

    full = sourcetext.load("cbo-demo-2022")
    loc = sourcetext.locate(full, "Universal coverage eliminates job lock across working-age adults while expanding outpatient labor supply.")
    task = {"kind": "topic", "item": {"id": "d1", "topic": "demo-topic"}, "spec": cfg["topics"]["demo-topic"], "countries": ["USA"]}
    verified = [{"section": "USA", "statement": "CBO testimony discusses job lock and labor supply.", "valence": "neutral", "data_year": 2022, "source_id": "cbo-demo-2022", "locator": loc}]
    stats = {}
    _, added1 = gr.persist_topic_claims(tmp_path, task, cached, verified, "gemini-3.1-pro-preview", today="2026-12-17", stats=stats)
    assert added1 == ["USA-demo_topic-001"]
    doc = json.loads((tmp_path / "data" / "topics" / "demo-topic.json").read_text(encoding="utf-8"))
    assert doc["sources"][0]["tier"] == 1 and doc["sources"][0]["type"] == "government"

    # Re-persisting the same anchored passage must be skipped as duplicate.
    stats2 = {}
    _, added2 = gr.persist_topic_claims(tmp_path, task, cached, verified, "gemini-3.1-pro-preview", today="2026-12-17", stats=stats2)
    assert added2 == [] and stats2["duplicate"] == 1


def test_gemini_runner_cold_retry(tmp_path, monkeypatch):
    import asyncio

    sys.path.insert(0, str(ROOT / "agent"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import gemini_runner as gr  # noqa: E402
    import sourcetext  # noqa: E402
    import verify_claims  # noqa: E402

    monkeypatch.setattr(sourcetext, "CACHE", tmp_path / ".cache")
    (tmp_path / ".cache").mkdir()
    src = tmp_path / "src.txt"
    passage = "Medicaid expansion in Michigan in 2016 was associated with improved self-reported job performance among enrollees."
    src.write_text(passage + " Additional trailing context for unique anchoring.", encoding="utf-8")
    sourcetext.cache_file("pmc-retry", str(src))

    class FakeSession:
        def __init__(self):
            self.calls = []

        def generate_json(self, model, prompt, temp):
            self.calls.append((model, prompt))
            if model == "flash-draft":
                return {"statement": "Michigan Medicaid expansion enrollees reported better job performance in 2016.", "keep": True}
            # Cold audit checks that prompt contains ONLY id/statement/passage, never drafting notes.
            assert "Auditor objection" not in prompt
            return [{"id": "RETRY-001", "supports": "pass", "reason": "Exact match"}]

    sess = FakeSession()
    failed = [({"source_id": "pmc-retry", "statement": "Coverage caused universal GDP gains.", "passage": passage}, "overclaimed causation")]
    passed = asyncio.run(gr.retry_cold_failures(
        sess, "flash-draft", "pro-review", failed, verify_claims, sourcetext, asyncio.Semaphore(2), lambda *a, **k: None
    ))
    assert len(passed) == 1
    assert passed[0]["statement"] == "Michigan Medicaid expansion enrollees reported better job performance in 2016."
