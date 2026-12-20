"""Compile a read-only SQLite FTS5 + indicator database for the advocacy chatbot.

Builds a single self-contained SQLite database from verified Atlas claims,
country profiles, official indicators, composite scores, and Track B research
reports, and exposes safe BM25 + indicator retrieval helpers.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = Path(__file__).resolve().parent / "atlas_chat.db"

TOPIC_HASHES = {
    "access-timeliness": "#access",
    "workforce-capacity": "#workforce",
    "public-health-diet": "#prevention",
    "health-equity": "#equity",
    "uhc-history": "#growth",
}

FTS_STOPWORDS = {
    "about", "after", "all", "also", "and", "are", "been", "being", "between",
    "both", "but", "can", "compare", "compared", "could", "does", "for", "from",
    "had", "has", "have", "how", "into", "more", "most", "much", "near", "not",
    "our", "out", "over", "should", "some", "system", "than", "that", "the",
    "their", "them", "there", "these", "they", "this", "what", "when", "where",
    "which", "who", "why", "with", "would",
}


def _strip_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, text[end + 5:]


def _topic_link(topic_id: str, config_topics: dict[str, Any]) -> str:
    if topic_id in TOPIC_HASHES:
        return TOPIC_HASHES[topic_id]
    spec = config_topics.get(topic_id, {})
    report = spec.get("report", "")
    if report:
        return f"#research-{Path(report).stem}"
    return "#research"


def _claim_year(claim: dict[str, Any], source: dict[str, Any]) -> str:
    yr = claim.get("data_year") or source.get("year")
    return str(yr) if yr is not None else ""


def build_database(root: Path = ROOT, out_path: Path = DEFAULT_DB) -> dict[str, int]:
    """Compile verified Atlas files into an indexed SQLite database."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    topics_cfg = json.loads((root / "config" / "topics.json").read_text(encoding="utf-8")).get("topics", {})

    conn = sqlite3.connect(out_path)
    conn.execute("PRAGMA journal_mode = DELETE;")
    conn.execute(
        """
        CREATE TABLE countries (
            iso3 TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            model_type TEXT,
            model_label TEXT,
            universal_coverage INTEGER,
            rank_overall INTEGER,
            score_overall REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE indicators (
            iso3 TEXT NOT NULL,
            country_name TEXT NOT NULL,
            indicator_id TEXT NOT NULL,
            label TEXT NOT NULL,
            unit TEXT,
            group_name TEXT,
            value REAL,
            year INTEGER,
            original_source TEXT,
            PRIMARY KEY (iso3, indicator_id)
        )
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE docs_fts USING fts5(
            doc_id UNINDEXED,
            kind UNINDEXED,
            iso3 UNINDEXED,
            title,
            section UNINDEXED,
            text,
            link UNINDEXED,
            source_title UNINDEXED,
            source_url UNINDEXED,
            data_year UNINDEXED,
            tokenize = 'porter unicode61'
        )
        """
    )
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    scores_raw = json.loads((root / "data" / "scores.json").read_text(encoding="utf-8"))
    score_by_iso: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(scores_raw.get("countries", []), 1):
        iso = row.get("iso3")
        if iso:
            score_by_iso[iso] = {
                "rank": row.get("rank") or idx,
                "score": row.get("overall") if row.get("overall") is not None else row.get("score"),
            }

    country_names: dict[str, str] = {}
    claim_count = 0
    report_count = 0
    indicator_count = 0

    for path in sorted((root / "data" / "countries").glob("*.json")):
        profile = json.loads(path.read_text(encoding="utf-8"))
        iso3 = profile["iso3"]
        name = profile["name"]
        country_names[iso3] = name
        model = profile.get("model") or {}
        sc = score_by_iso.get(iso3, {})
        uhc = 1 if (profile.get("universal_coverage") or {}).get("meets_definition") else 0
        conn.execute(
            "INSERT INTO countries VALUES (?, ?, ?, ?, ?, ?, ?)",
            (iso3, name, model.get("type", ""), model.get("label", ""), uhc, sc.get("rank"), sc.get("score")),
        )
        sources = {s["id"]: s for s in profile.get("sources", [])}
        for section, claims in profile.get("sections", {}).items():
            for claim in claims:
                src = sources.get(claim.get("source_id", ""), {})
                conn.execute(
                    "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        claim["id"],
                        "country_claim",
                        iso3,
                        f"{name} ({iso3}) {section}",
                        section,
                        claim["statement"],
                        f"#{iso3}",
                        src.get("title") or src.get("publisher") or "",
                        src.get("url") or "",
                        _claim_year(claim, src),
                    ),
                )
                claim_count += 1

    for path in sorted((root / "data" / "topics").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        tid = doc["id"]
        title = doc.get("title") or tid
        link = _topic_link(tid, topics_cfg)
        sources = {s["id"]: s for s in doc.get("sources", [])}
        for section, claims in doc.get("sections", {}).items():
            iso3 = "ALL" if section == "cross_country" else section
            for claim in claims:
                src = sources.get(claim.get("source_id", ""), {})
                conn.execute(
                    "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        claim["id"],
                        "topic_claim",
                        iso3,
                        f"{title} ({iso3})",
                        section,
                        claim["statement"],
                        link,
                        src.get("title") or src.get("publisher") or "",
                        src.get("url") or "",
                        _claim_year(claim, src),
                    ),
                )
                claim_count += 1

    for path in sorted((root / "docs" / "research").glob("*.md")):
        meta, body = _strip_front_matter(path.read_text(encoding="utf-8"))
        clean = re.sub(r"\[\[([^\]]+)\]\]", "", body)
        title = meta.get("title") or path.stem
        link = f"#research-{path.stem}"
        chunks = re.split(r"\n(?=#{1,3}\s)", clean)
        for idx, chunk in enumerate(chunks):
            snippet = " ".join(chunk.strip().split())
            if len(snippet) < 80:
                continue
            conn.execute(
                "INSERT INTO docs_fts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"report:{path.stem}:{idx}",
                    "research_report",
                    "USA",
                    title,
                    meta.get("label") or "Track B research",
                    snippet[:2200],
                    link,
                    title,
                    "",
                    str(meta.get("date") or "")[:4],
                ),
            )
            report_count += 1

    for path in sorted((root / "data" / "indicators").glob("*.json")):
        ind_doc = json.loads(path.read_text(encoding="utf-8"))
        iso3 = ind_doc["iso3"]
        cname = country_names.get(iso3, iso3)
        for item in ind_doc.get("indicators", []):
            if item.get("value") is None:
                continue
            conn.execute(
                "INSERT INTO indicators VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    iso3,
                    cname,
                    item["id"],
                    item["label"],
                    item.get("unit") or "",
                    item.get("group") or "",
                    float(item["value"]),
                    item.get("year"),
                    item.get("original_source") or "",
                ),
            )
            indicator_count += 1

    counts = {
        "countries": len(country_names),
        "claims": claim_count,
        "report_sections": report_count,
        "indicators": indicator_count,
        "built_on": dt.date.today().isoformat(),
    }
    for key, val in counts.items():
        conn.execute("INSERT INTO meta VALUES (?, ?)", (key, str(val)))

    conn.commit()
    conn.close()
    return {
        "countries": len(country_names),
        "claims": claim_count,
        "report_sections": report_count,
        "indicators": indicator_count,
    }


def _safe_fts_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]{2,}", query.lower())
    filtered = [t for t in tokens if t not in FTS_STOPWORDS and t not in {"and", "or", "not", "near"}]
    chosen = (filtered or tokens)[:10]
    if not chosen:
        return ""
    return " OR ".join(f'"{t}"' for t in chosen)


def detect_countries(conn: sqlite3.Connection, query: str) -> list[str]:
    """Identify country ISO3 codes mentioned by code or name in query, defaulting to USA first."""
    q_low = query.lower()
    rows = conn.execute("SELECT iso3, name FROM countries").fetchall()
    matched: list[str] = []
    if re.search(r"\b(us|u\.s\.|u\.s\.a\.|usa|america|united states)\b", q_low):
        matched.append("USA")
    aliases = {
        r"\b(uk|u\.k\.|britain|england|nhs)\b": "GBR",
        r"\bkorea\b": "KOR",
        r"\bholland\b": "NLD",
    }
    for pat, iso in aliases.items():
        if re.search(pat, q_low) and iso not in matched:
            matched.append(iso)
    tokens_upper = set(re.findall(r"\b[A-Z]{3}\b", query))
    for iso3, name in rows:
        if iso3 in tokens_upper or re.search(rf"\b{re.escape(name.lower())}\b", q_low):
            if iso3 not in matched:
                matched.append(iso3)
    if "USA" not in matched:
        matched.insert(0, "USA")
    return matched[:4]


def search_atlas(db_path: Path, query: str, limit: int = 8) -> dict[str, Any]:
    """Search claims, Track B reports, and indicator comparisons from compiled SQLite DB."""
    if not db_path.exists():
        raise FileNotFoundError(f"Atlas chat index missing: {db_path}")

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        target_countries = detect_countries(conn, query)
        fts_expr = _safe_fts_query(query)
        docs: list[dict[str, Any]] = []
        if fts_expr:
            scope = list(dict.fromkeys([*target_countries, "ALL"]))
            scope_ph = ",".join("?" for _ in scope)
            focused = conn.execute(
                f"""
                SELECT doc_id, kind, iso3, title, section, text, link, source_title, source_url, data_year,
                       bm25(docs_fts, 2.0, 1.0) AS rank
                FROM docs_fts
                WHERE docs_fts MATCH ? AND iso3 IN ({scope_ph})
                ORDER BY rank
                LIMIT ?
                """,
                (fts_expr, *scope, limit),
            ).fetchall()
            docs = [dict(r) for r in focused]
            if len(docs) < limit:
                seen_ids = {d["doc_id"] for d in docs}
                broad = conn.execute(
                    """
                    SELECT doc_id, kind, iso3, title, section, text, link, source_title, source_url, data_year,
                           bm25(docs_fts, 2.0, 1.0) AS rank
                    FROM docs_fts
                    WHERE docs_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (fts_expr, limit * 2),
                ).fetchall()
                for r in broad:
                    if r["doc_id"] not in seen_ids:
                        docs.append(dict(r))
                        seen_ids.add(r["doc_id"])
                        if len(docs) >= limit:
                            break

        placeholders = ",".join("?" for _ in target_countries)
        key_ids = (
            "SH.XPD.CHEX.PP.CD", "SH.XPD.OOPC.CH.ZS", "OECD_COVERAGE",
            "GOV_HEALTH_PC", "OECD_AVG_WAGE", "TOTAL_HEALTH_PCT_AVG_WAGE", "OOP_PCT_AVG_WAGE",
            "OECD_TREATABLE_MORT", "OECD_PREVENTABLE_MORT", "SP.DYN.LE00.IN",
            "NCD_BMI_30A", "M_Est_smk_curr_std", "WHOSIS_000002",
            "ESTAT_UNMET_ANY_Q1", "ESTAT_UNMET_ANY_Q5",
        )
        key_ph = ",".join("?" for _ in key_ids)
        ind_rows = conn.execute(
            f"""
            SELECT iso3, country_name, indicator_id, label, unit, value, year
            FROM indicators
            WHERE iso3 IN ({placeholders}) AND indicator_id IN ({key_ph})
            ORDER BY indicator_id, iso3
            """,
            (*target_countries, *key_ids),
        ).fetchall()

        country_rows = conn.execute(
            f"SELECT iso3, name, model_label, universal_coverage, rank_overall, score_overall FROM countries WHERE iso3 IN ({placeholders})",
            target_countries,
        ).fetchall()
        meta_rows = dict(conn.execute("SELECT key, value FROM meta").fetchall())
        return {
            "target_countries": target_countries,
            "countries": [dict(r) for r in country_rows],
            "docs": docs,
            "indicators": [dict(r) for r in ind_rows],
            "meta": meta_rows,
        }
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Atlas chatbot SQLite FTS5 index.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=DEFAULT_DB)
    args = parser.parse_args(argv)
    stats = build_database(root=args.root, out_path=args.out)
    print(f"Built {args.out}: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
