"""Bundle data/ into site/data/ for the static site.

  python scripts/build_site_data.py

Writes site/data/index.json (one row per country) and copies each country
profile and indicator file. Also renders the research reports in
docs/research/*.md (front matter: title, label, date, track, summary) into
site/data/research.json. Used by the deploy workflow and for local previews.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "data"
RESEARCH = ROOT / "docs" / "research"


def research_reports() -> list[dict]:
    """Each docs/research/*.md report as {slug, title, label, date, track, summary, html}, newest first.

    A report from an investigation run cites anchored claims as [[claim id]]
    (data/topics/). Each becomes a numbered link to its source (not a #
    anchor, which the site's hash router would treat as a page), and an
    evidence list in the same order (statement, source, location, check
    status) is added at the end.
    """
    import html as htmllib

    import markdown

    sys.path.insert(0, str(ROOT / "scripts"))
    import topics

    evidence = topics.claims_by_id()
    reports = []
    for f in sorted(RESEARCH.glob("*.md")):
        meta, text = topics.front_matter(f.read_text(encoding="utf-8"))
        cited = topics.refs(text)
        number = {cid: n for n, cid in enumerate(cited, 1)}

        def cite(m):
            cid = m.group(1)
            claim, source = evidence.get(cid, ({}, {}))
            url = htmllib.escape(source.get("url", ""), quote=True)
            label = htmllib.escape(f"{source.get('publisher', '')} {source.get('year', '')}".strip(), quote=True)
            return f'<sup class="cite"><a href="{url}" title="{label}">{number[cid]}</a></sup>'

        text = topics.REF.sub(cite, text)
        body = markdown.markdown(text, extensions=["tables", "sane_lists"])
        if cited:
            items = []
            for cid in cited:
                claim, source = evidence.get(cid, ({}, {}))
                v = claim.get("verification", {})
                ok = v.get("passage_found") == "pass" and v.get("supports") == "pass"
                loc = claim.get("locator") or {}
                where = ", ".join(([f"p. {loc['page']}"] if loc.get("page") is not None else [])
                                  + [str(loc[k]) for k in ("section", "table", "figure") if loc.get(k)])
                items.append(
                    f'<li>{htmllib.escape(claim.get("statement", cid))} '
                    f'<span class="ev-meta"><a href="{htmllib.escape(source.get("url", ""), quote=True)}">'
                    f'{htmllib.escape(source.get("title", "source"))}</a>, {htmllib.escape(source.get("publisher", ""))} '
                    f'{htmllib.escape(str(source.get("year", "")))}{", " + htmllib.escape(where) if where else ""} · '
                    f'{"verified" if ok else "awaiting verification"} · <code>{cid}</code></span></li>')
            body += '<h2>Evidence</h2><p>Each numbered fact above links to its source and is an anchored claim that passed both atlas checks: the passage is still in the source unchanged, and a separate review confirmed it supports the statement.</p><ol class="evidence">' + "".join(items) + "</ol>"
        body = body.replace('<a href="http', '<a target="_blank" rel="noopener" href="http')
        reports.append({"slug": f.stem, "title": meta.get("title", f.stem), "label": meta.get("label", ""),
                        "date": meta.get("date", ""), "track": meta.get("track", ""),
                        "summary": meta.get("summary", ""), "html": body})
    return sorted(reports, key=lambda r: r["date"], reverse=True)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "countries").mkdir(parents=True)
    (OUT / "indicators").mkdir(parents=True)

    index = []
    for f in sorted((DATA / "countries").glob("*.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        claims = [c for cs in p["sections"].values() for c in cs]
        verified = sum(1 for c in claims if c["verification"]["passage_found"] == "pass"
                       and c["verification"]["supports"] == "pass")
        index.append({
            "iso3": p["iso3"], "name": p["name"], "status": p["status"],
            "model_type": p["model"]["type"], "model": p["model"]["label"],
            "system_as_of": p["system_as_of"], "claims": len(claims), "verified": verified,
            "sources": len(p["sources"]), "is_baseline": p.get("is_baseline", False),
        })
        shutil.copy(f, OUT / "countries" / f.name)

    for f in sorted((DATA / "indicators").glob("*.json")):
        shutil.copy(f, OUT / "indicators" / f.name)

    # Topic studies (data/topics/<id>.json) go out whole; the site shows verified claims only.
    (OUT / "topics").mkdir()
    topic_files = sorted((DATA / "topics").glob("*.json"))
    topic_verified = 0
    for f in topic_files:
        tdoc = json.loads(f.read_text(encoding="utf-8"))
        for claims in tdoc.get("sections", {}).values():
            topic_verified += sum(
                1 for c in claims
                if c.get("verification", {}).get("passage_found") == "pass"
                and c.get("verification", {}).get("supports") == "pass"
            )
        shutil.copy(f, OUT / "topics" / f.name)

    ind_count = 0
    for f in sorted((OUT / "indicators").glob("*.json")):
        ind_doc = json.loads(f.read_text(encoding="utf-8"))
        ind_count += sum(1 for item in ind_doc.get("indicators", []) if item.get("value") is not None)

    # Drug price comparisons (data/drug_prices/<edition>.json); the newest edition is
    # also written as latest.json, which the Drug prices page reads.
    editions = sorted((DATA / "drug_prices").glob("*.json")) if (DATA / "drug_prices").exists() else []
    if editions:
        (OUT / "drug_prices").mkdir()
        for f in editions:
            shutil.copy(f, OUT / "drug_prices" / f.name)
        shutil.copy(editions[-1], OUT / "drug_prices" / "latest.json")

    (OUT / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    research = research_reports() if RESEARCH.exists() else []
    (OUT / "research.json").write_text(json.dumps(research, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Same data as one script file, so the site also works when index.html is
    # opened straight from disk (browsers block fetch() on file:// pages).
    # Adoption years for the Cost growth page, each tied to a verified profile claim.
    uhc = ROOT / "config" / "uhc_years.json"
    uhc_years = json.loads(uhc.read_text(encoding="utf-8")) if uhc.exists() else {"countries": {}}
    (OUT / "uhc_years.json").write_text(json.dumps(uhc_years, ensure_ascii=False) + "\n", encoding="utf-8")

    scores = DATA / "scores.json"
    if scores.exists():
        shutil.copy(scores, OUT / "scores.json")
    plan_path = ROOT / "config" / "research_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {"track_b": []}
    (OUT / "research_plan.json").write_text(json.dumps(plan, ensure_ascii=False) + "\n", encoding="utf-8")

    telemetry = {
        "countries": len(index),
        "claims_verified": sum(r["verified"] for r in index) + topic_verified,
        "topics": len(topic_files),
        "reports": len(research),
        "indicators": ind_count,
        "built_on": dt.date.today().isoformat(),
    }
    (OUT / "telemetry.json").write_text(json.dumps(telemetry, indent=2) + "\n", encoding="utf-8")

    bundle = {
        "data/index.json": index,
        "data/research.json": research,
        "data/uhc_years.json": uhc_years,
        "data/research_plan.json": plan,
        "data/telemetry.json": telemetry,
    }
    if scores.exists():
        bundle["data/scores.json"] = json.loads(scores.read_text(encoding="utf-8"))
    for f in sorted(OUT.glob("*/*.json")):
        bundle[f"data/{f.parent.name}/{f.name}"] = json.loads(f.read_text(encoding="utf-8"))
    (OUT / "bundle.js").write_text(
        "window.ATLAS_DATA = " + json.dumps(bundle, ensure_ascii=False) + ";\n", encoding="utf-8")

    import os

    chat_url = os.environ.get("CHAT_API_URL", "").strip().rstrip("/")
    chat_cfg = {"enabled": bool(chat_url), "endpoint": chat_url}
    (OUT / "chat-config.json").write_text(json.dumps(chat_cfg) + "\n", encoding="utf-8")

    print(f"site/data: {len(index)} profiles, indicators for {len(list((OUT / 'indicators').glob('*.json')))} countries")


if __name__ == "__main__":
    main()
