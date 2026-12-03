"""Bundle data/ into site/data/ for the static site.

  python scripts/build_site_data.py

Writes site/data/index.json (one row per country) and copies each country
profile and indicator file. Also renders the research reports in
docs/research/*.md (front matter: title, label, date, track, summary) into
site/data/research.json. Used by the deploy workflow and for local previews.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "data"
RESEARCH = ROOT / "docs" / "research"


def research_reports() -> list[dict]:
    """Each docs/research/*.md report as {slug, title, label, date, track, summary, html}, newest first."""
    import markdown

    reports = []
    for f in sorted(RESEARCH.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        meta: dict[str, str] = {}
        if text.startswith("---\n"):
            head, text = text[4:].split("\n---\n", 1)
            for line in head.splitlines():
                key, _, value = line.partition(":")
                meta[key.strip()] = value.strip()
        html = markdown.markdown(text, extensions=["tables", "sane_lists"])
        html = html.replace('<a href="http', '<a target="_blank" rel="noopener" href="http')
        reports.append({"slug": f.stem, "title": meta.get("title", f.stem), "label": meta.get("label", ""),
                        "date": meta.get("date", ""), "track": meta.get("track", ""),
                        "summary": meta.get("summary", ""), "html": html})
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
    for f in sorted((DATA / "topics").glob("*.json")):
        shutil.copy(f, OUT / "topics" / f.name)

    (OUT / "index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    research = research_reports() if RESEARCH.exists() else []
    (OUT / "research.json").write_text(json.dumps(research, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    # Same data as one script file, so the site also works when index.html is
    # opened straight from disk (browsers block fetch() on file:// pages).
    scores = DATA / "scores.json"
    if scores.exists():
        shutil.copy(scores, OUT / "scores.json")
    bundle = {"data/index.json": index, "data/research.json": research}
    if scores.exists():
        bundle["data/scores.json"] = json.loads(scores.read_text(encoding="utf-8"))
    for f in sorted(OUT.glob("*/*.json")):
        bundle[f"data/{f.parent.name}/{f.name}"] = json.loads(f.read_text(encoding="utf-8"))
    (OUT / "bundle.js").write_text(
        "window.ATLAS_DATA = " + json.dumps(bundle, ensure_ascii=False) + ";\n", encoding="utf-8")

    print(f"site/data: {len(index)} profiles, indicators for {len(list((OUT / 'indicators').glob('*.json')))} countries")


if __name__ == "__main__":
    main()
