"""3-stage async Vertex AI Gemini pipeline for unattended Cloud Run research runs.

Stage 0 (Python, $0 AI):
  - Picks one work item (backfill -> open topic/investigation with Track B
    brief-pause guard -> next unresearched/stale country).
  - Pulls official indicators (scripts/fetch_indicators.py) and warms GCS cache.
Stage 1 (Flash-Lite + sourcetext.py FTS5 + Playwright):
  - Searches Europe PMC / PubMed and picks candidate URLs + FTS5 queries.
  - Fetches & indexes sources into SQLite FTS5 (0-token passage retrieval).
Stage 2 (Async Flash):
  - Reads compact ~1.5 KB FTS5 passages in parallel (no full-PDF context bloat),
    drafts paraphrased claims, anchors SHA-256 offsets, and runs code gates.
Stage 3 (Isolated Pro Cold Wall + Report Synth):
  - Enforces strict isolation in code: reviewer receives ONLY claim_id,
    statement, and anchored passage (never drafting notes). Max 1 retry.
  - Generates investigation report + structured "Veer Check" PR digest.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# Published per-1M-token USD rates for ledger estimation.
PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.7-flash": (0.75, 3.75),
    "gemini-3.1-pro": (3.00, 15.00),
    "gemini-3.1-pro-preview": (3.00, 15.00),
}


def estimate_cost_usd(usage_by_model: dict[str, dict[str, int]]) -> float:
    total = 0.0
    for model, counts in usage_by_model.items():
        in_rate, out_rate = PRICING_PER_MTOK.get(model, (1.50, 7.50))
        total += (counts.get("inputTokens", 0) / 1_000_000) * in_rate
        total += (counts.get("outputTokens", 0) / 1_000_000) * out_rate
    return round(total, 4)


def _sh(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check)


def _remote_branches(work: Path) -> set[str]:
    res = _sh(["git", "ls-remote", "--heads", "origin"], cwd=work, check=False)
    branches = set()
    for line in res.stdout.splitlines():
        if "\trefs/heads/" in line:
            branches.add(line.split("\trefs/heads/", 1)[1].strip())
    return branches


def _open_investigation_prs(work: Path) -> set[str]:
    res = _sh(["gh", "pr", "list", "--state", "open", "--json", "headRefName"], cwd=work, check=False)
    if res.returncode != 0 or not res.stdout.strip():
        return set()
    try:
        return {r["headRefName"] for r in json.loads(res.stdout)}
    except ValueError:
        return set()


def _builds_on_ready(work: Path, topic_spec: dict) -> tuple[bool, str | None]:
    """Pause dependent Track B steps until prerequisite reports exist and aren't WIP."""
    for rel in topic_spec.get("builds_on", []):
        p = work / rel
        if not p.exists():
            return False, f"prerequisite report missing: {rel}"
        head = p.read_text(encoding="utf-8")[:600]
        if "Work in progress" in head:
            return False, f"prerequisite report still WIP: {rel}"
    return True, None


def select_work_item(work: Path, preferred_countries: list[str] | None = None) -> dict[str, Any]:
    """Stage 0 deterministic work picker (mirrors CLAUDE.md priority with Track B pause guard)."""
    sys.path.insert(0, str(work / "scripts"))
    import topics  # noqa: E402

    remote = _remote_branches(work)

    # 1. Backfill first.
    backfill_path = work / "config" / "backfill.json"
    if backfill_path.exists():
        bf = json.loads(backfill_path.read_text(encoding="utf-8"))
        for item in bf.get("items", []):
            if item.get("status") == "open":
                iso3 = item["iso3"]
                branch = f"atlas/backfill-{iso3.lower()}"
                return {"kind": "backfill", "item": item, "countries": [iso3], "branch": branch}

    # 2. Topic or investigation queue, respecting Track B brief-pause guard.
    cfg = topics.config()
    open_prs = _open_investigation_prs(work)
    for item in cfg.get("queue", []):
        if item.get("status") != "open":
            continue
        spec = cfg["topics"][item["topic"]]
        branch = f"atlas/topic-{item['id']}"
        legacy_branch = f"claude/topic-{item['id']}"
        if spec.get("kind") == "investigation":
            ok, reason = _builds_on_ready(work, spec)
            if not ok:
                continue
            # Never auto-chain a new investigation if an earlier Track B PR is still awaiting review.
            if any(b.startswith(("atlas/topic-trackb-", "claude/topic-trackb-")) for b in open_prs):
                continue
        use_branch = legacy_branch if legacy_branch in remote else branch
        return {"kind": spec.get("kind", "topic"), "item": item, "spec": spec,
                "countries": item.get("countries", []), "branch": use_branch}

    # 3. Next unresearched country in config/countries.json wave order.
    countries_cfg = json.loads((work / "config" / "countries.json").read_text(encoding="utf-8"))
    ordered = [c["iso3"] for w in countries_cfg.get("waves", []) for c in w.get("countries", [])]
    if preferred_countries:
        pref = [c for c in preferred_countries if c in ordered]
        ordered = pref + [c for c in ordered if c not in pref]

    for iso3 in ordered:
        profile_path = work / "data" / "countries" / f"{iso3}.json"
        legacy_br = f"claude/research-{iso3.lower()}"
        new_br = f"atlas/research-{iso3.lower()}"
        if not profile_path.exists() and legacy_br not in remote and new_br not in remote:
            return {"kind": "country", "iso3": iso3, "countries": [iso3], "branch": new_br}

    # 4. Stale (>6 months) or needs_review profiles.
    cutoff = (dt.date.today() - dt.timedelta(days=180)).isoformat()
    for iso3 in ordered:
        p = work / "data" / "countries" / f"{iso3}.json"
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("status") == "needs_review" or data.get("system_as_of", "") < cutoff:
            return {"kind": "country_refresh", "iso3": iso3, "countries": [iso3],
                    "branch": f"atlas/refresh-{iso3.lower()}"}

    return {"kind": "none"}


def sync_gcs_cache(work: Path, bucket: str | None, direction: str) -> None:
    """Sync .cache/sources with gs://<bucket>/cache/ so Cloud Run jobs reuse FTS5 indexes."""
    if not bucket:
        return
    try:
        from google.cloud import storage
    except ImportError:
        return
    local_dir = work / ".cache" / "sources"
    local_dir.mkdir(parents=True, exist_ok=True)
    b = storage.Client().bucket(bucket)
    if direction == "down":
        for blob in b.list_blobs(prefix="cache/"):
            name = blob.name[len("cache/"):]
            if name and "/" not in name:
                dst = local_dir / name
                if not dst.exists():
                    blob.download_to_filename(str(dst))
    elif direction == "up":
        for f in local_dir.iterdir():
            if f.is_file() and f.suffix in (".txt", ".json", ".sqlite"):
                b.blob(f"cache/{f.name}").upload_from_filename(str(f))


USER_AGENT = "AtlasResearchAgent/1.0 (+https://healthcare.johnbojanski.com)"
_STOPWORDS = {
    "about", "affect", "after", "against", "among", "and", "are", "between", "both",
    "countries", "country", "does", "each", "establish", "from", "have", "health",
    "healthcare", "how", "into", "leave", "more", "other", "peer", "population",
    "studies", "system", "that", "their", "them", "these", "this", "through", "universal",
    "versus", "what", "which", "with", "would",
}


def _fallback_epmc_queries(task: dict[str, Any]) -> list[str]:
    """Deterministic Open Access Europe PMC fallback queries without fragile syntax."""
    spec = task.get("spec") or {}
    raw = " ".join([
        str(spec.get("title") or ""),
        " ".join(spec.get("find") or []) if isinstance(spec.get("find"), list) else str(spec.get("find") or ""),
        str(spec.get("question") or ""),
    ])
    words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", raw) if w.lower() not in _STOPWORDS]
    uniq = list(dict.fromkeys(words))
    queries = []
    if len(uniq) >= 3:
        queries.append(f"({' OR '.join(uniq[:4])}) AND (health OR healthcare) AND OPEN_ACCESS:Y")
    queries = [
        '("job lock" OR "labor supply" OR absenteeism OR productivity) AND ("United States" OR Medicaid OR ACA OR OECD) AND OPEN_ACCESS:Y',
        '("universal health coverage" OR "health insurance") AND ("economic growth" OR GDP OR "employment") AND (OECD OR Germany OR Finland OR Japan OR Netherlands) AND OPEN_ACCESS:Y',
        '("preventable hospitalization" OR "primary care") AND ("hospital capacity" OR "health expenditure") AND ("United States" OR OECD) AND OPEN_ACCESS:Y',
    ]
    if len(uniq) >= 3:
        queries.insert(0, f"({' OR '.join(uniq[:4])}) AND (\"United States\" OR OECD OR Germany OR Japan OR Netherlands) AND OPEN_ACCESS:Y")
    return queries[:3]


def _normalize_epmc_query(raw: str) -> str:
    q = " ".join(str(raw or "").split())
    if not q:
        return ""
    if "OPEN_ACCESS:" not in q.upper():
        q = f"({q}) AND OPEN_ACCESS:Y"
    return q


def search_europe_pmc(query: str, max_results: int = 8, log_fn=None) -> list[dict[str, Any]]:
    """Deterministic Europe PMC metadata search (Tier 2 peer-reviewed literature, relevance-sorted)."""
    today_yr = dt.date.today().year
    min_yr = today_yr - 10
    scoped_q = query if "PUB_YEAR" in query.upper() else f"({query}) AND PUB_YEAR:[{min_yr} TO {today_yr}]"
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode({
        "query": scoped_q,
        "format": "json",
        "pageSize": max_results,
    })
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        if log_fn:
            log_fn("WARNING", "europe pmc search failed", query=query[:140], error=str(exc)[:200])
        return []
    out: list[dict[str, Any]] = []
    for r in data.get("resultList", {}).get("result", []):
        pmcid = r.get("pmcid")
        if not pmcid:
            continue
        digits = re.sub(r"\D", "", pmcid)
        if not digits:
            continue
        pmc_norm = f"PMC{digits}"
        epmc_xml = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc_norm}/fullTextXML"
        ncbi_xml = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={digits}"
        ncbi_html = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_norm}/"
        epmc_pdf = f"https://europepmc.org/backend/ptpmcrender.fcgi?accid={pmc_norm}&blobtype=pdf"
        landing = f"https://europepmc.org/article/PMC/{digits}"
        doi_url = f"https://doi.org/{r['doi']}" if r.get("doi") else ncbi_html
        out.append({
            "source_id": f"pmc-{digits}",
            "pmcid": pmc_norm,
            "title": r.get("title", ""),
            "year": str(r.get("pubYear", "")),
            "journal": r.get("journalTitle", ""),
            "doi": r.get("doi", ""),
            "url": doi_url,
            "text_url": epmc_xml,
            "fallback_urls": [ncbi_xml, ncbi_html, epmc_pdf, landing],
        })
    return out


def search_ncbi_pmc(query: str, max_results: int = 8, log_fn=None) -> list[dict[str, Any]]:
    """Fallback Open Access search via NIH/NLM NCBI E-utilities PMC (esearch + esummary)."""
    clean = re.sub(r"\bAND\s+OPEN_ACCESS:[YN]\b", "", str(query or ""), flags=re.IGNORECASE)
    clean = re.sub(r"\bOPEN_ACCESS:[YN]\b", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ()")
    if not clean:
        clean = "universal health coverage productivity"
    today_yr = dt.date.today().year
    min_yr = today_yr - 10
    term = f'({clean}) AND "open access"[Filter] AND {min_yr}:{today_yr}[dp]'

    def _get_json(endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{endpoint}?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        search_data = _get_json("esearch.fcgi", {
            "db": "pmc",
            "retmode": "json",
            "sort": "relevance",
            "retmax": max_results,
            "term": term,
        })
        idlist = [re.sub(r"\D", "", str(x)) for x in search_data.get("esearchresult", {}).get("idlist", [])]
        idlist = [x for x in idlist if x]
        if not idlist:
            kw = " ".join(re.findall(r"[A-Za-z0-9]{3,}", clean)[:6])
            if kw and kw != clean:
                time.sleep(0.4)
                search_data = _get_json("esearch.fcgi", {
                    "db": "pmc",
                    "retmode": "json",
                    "sort": "relevance",
                    "retmax": max_results,
                    "term": f'({kw}) AND "open access"[Filter] AND {min_yr}:{today_yr}[dp]',
                })
                idlist = [re.sub(r"\D", "", str(x)) for x in search_data.get("esearchresult", {}).get("idlist", [])]
                idlist = [x for x in idlist if x]
        if not idlist:
            return []
        time.sleep(0.4)
        sum_data = _get_json("esummary.fcgi", {
            "db": "pmc",
            "retmode": "json",
            "id": ",".join(idlist[:max_results]),
        })
    except Exception as exc:
        if log_fn:
            log_fn("WARNING", "ncbi pmc search failed", query=query[:140], error=str(exc)[:200])
        return []

    result_map = sum_data.get("result", {})
    out: list[dict[str, Any]] = []
    for digits in idlist[:max_results]:
        doc = result_map.get(digits)
        if not isinstance(doc, dict):
            continue
        pmc_norm = f"PMC{digits}"
        doi = ""
        for aid in doc.get("articleids", []):
            if isinstance(aid, dict) and aid.get("idtype") == "doi":
                doi = str(aid.get("value") or "")
                break
        ncbi_xml = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={digits}"
        ncbi_html = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_norm}/"
        epmc_xml = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc_norm}/fullTextXML"
        doi_url = f"https://doi.org/{doi}" if doi else ncbi_html
        out.append({
            "source_id": f"pmc-{digits}",
            "pmcid": pmc_norm,
            "title": str(doc.get("title") or ""),
            "year": str(doc.get("pubdate") or "")[:4],
            "journal": str(doc.get("fulljournalname") or doc.get("source") or "PMC"),
            "doi": doi,
            "url": doi_url,
            "text_url": ncbi_xml,
            "fallback_urls": [ncbi_html, epmc_xml, doi_url],
        })
    return out


def _clean_year(raw: Any, fallback: int) -> int:
    m = re.search(r"(19|20)\d{2}", str(raw or ""))
    return int(m.group(0)) if m else fallback


def _load_known_sources(work: Path) -> dict[str, dict[str, Any]]:
    """Collect known authoritative source metadata from existing data/topics and data/countries files."""
    known: dict[str, dict[str, Any]] = {}
    for folder in (work / "data" / "topics", work / "data" / "countries"):
        if not folder.exists():
            continue
        for f in sorted(folder.glob("*.json")):
            try:
                doc = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for s in doc.get("sources", []):
                if isinstance(s, dict) and s.get("id") and s["id"] not in known:
                    known[s["id"]] = s
    return known


def _cached_relevant_sources(
    work: Path,
    sourcetext_mod,
    fts_queries: list[str],
    known_sources: dict[str, dict[str, Any]],
    exclude_ids: set[str],
    max_sources: int = 4,
) -> list[dict[str, Any]]:
    """Find up to max_sources pre-cached Tier 1/recent sources in .cache/sources matching FTS queries."""
    min_year = dt.date.today().year - 10
    scored: list[tuple[int, int, str, dict[str, Any], list[dict[str, Any]]]] = []
    cache_dir = getattr(sourcetext_mod, "CACHE", work / ".cache" / "sources")
    if not cache_dir.exists():
        return []
    for txt_file in sorted(cache_dir.glob("*.txt")):
        sid = txt_file.stem
        if sid in exclude_ids or sid not in known_sources:
            continue
        meta = known_sources[sid]
        yr = _clean_year(meta.get("year"), 0)
        if yr and yr < min_year:
            continue
        seen_offsets: set[tuple[int, int]] = set()
        hits: list[dict[str, Any]] = []
        for q in fts_queries[:4]:
            try:
                for h in sourcetext_mod.search(sid, q, limit=2):
                    key = (h["char_start"], h["char_end"])
                    if key not in seen_offsets:
                        seen_offsets.add(key)
                        hits.append(h)
            except Exception:
                continue
        if len(hits) >= 2:
            tier = int(meta.get("tier") or 2)
            scored.append((tier, -len(hits), sid, meta, hits[:8]))
    scored.sort(key=lambda row: (row[0], row[1], row[2]))
    out: list[dict[str, Any]] = []
    for _, _, sid, meta, hits in scored[:max_sources]:
        out.append({
            **meta,
            "source_id": sid,
            "hits": hits,
        })
    return out


def persist_topic_claims(
    work: Path,
    task: dict[str, Any],
    indexed_sources: list[dict[str, Any]],
    verified_claims: list[dict[str, Any]],
    review_model: str,
    today: str | None = None,
    stats: dict[str, int] | None = None,
) -> tuple[Path, list[str]]:
    """Write cold-verified claims and source metadata into data/topics/<id>.json."""
    sys.path.insert(0, str(work / "scripts"))
    import anchor  # noqa: E402
    import sourcetext  # noqa: E402
    import topics  # noqa: E402

    today = today or dt.date.today().isoformat()
    today_year = int(today[:4])
    topic_id = task["item"]["topic"]
    spec = task["spec"]
    path = work / "data" / "topics" / f"{topic_id}.json"
    if not path.exists():
        topics.new_topic(topic_id)
    doc = json.loads(path.read_text(encoding="utf-8"))
    slug = topics.slug(topic_id)
    allowed_sections = set(task.get("countries") or []) | {topics.CROSS}

    existing_ids = {c["id"] for cs in doc["sections"].values() for c in cs}
    existing_anchors = {
        (c.get("source_id"), (c.get("locator") or {}).get("passage_sha256"))
        for cs in doc["sections"].values() for c in cs
    }
    by_src = {s["source_id"]: s for s in indexed_sources}
    existing_sids = {s["id"] for s in doc["sources"]}
    added_ids: list[str] = []

    for c in verified_claims:
        sid = c["source_id"]
        src_meta = by_src.get(sid, {})
        sec = c.get("section", topics.CROSS)
        if sec not in allowed_sections:
            sec = "USA" if "USA" in allowed_sections else topics.CROSS
        limit = (
            spec.get("max_cross_country_claims")
            if sec == topics.CROSS
            else spec.get("max_claims_by_section", {}).get(sec, spec.get("max_claims_per_country"))
        )
        bucket = doc["sections"].setdefault(sec, [])
        if limit and len(bucket) >= limit:
            if stats is not None:
                stats["section_limit"] = stats.get("section_limit", 0) + 1
            continue
        data_year = _clean_year(c.get("data_year"), _clean_year(src_meta.get("year"), today_year))
        if data_year < today_year - 10 and not c.get("historical"):
            if stats is not None:
                stats["old_year"] = stats.get("old_year", 0) + 1
            continue
        txt = sourcetext.load(sid) or ""
        loc_raw = c.get("locator") or {}
        if not txt or not loc_raw.get("passage_sha256"):
            if stats is not None:
                stats["invalid_locator"] = stats.get("invalid_locator", 0) + 1
            continue
        anchor_key = (sid, loc_raw.get("passage_sha256"))
        if anchor_key in existing_anchors:
            if stats is not None:
                stats["duplicate"] = stats.get("duplicate", 0) + 1
            continue
        existing_anchors.add(anchor_key)

        prefix = topics.CROSS_PREFIX if sec == topics.CROSS else sec
        n = 1
        while f"{prefix}-{slug}-{n:03d}" in existing_ids:
            n += 1
        cid = f"{prefix}-{slug}-{n:03d}"
        existing_ids.add(cid)

        loc: dict[str, Any] = {}
        page = anchor.pdf_page(txt, loc_raw["char_start"])
        if page is not None:
            loc["page"] = page
        else:
            loc["section"] = "Full text"
        loc.update(loc_raw)
        extractor = sourcetext.extracted_with(sid)
        if extractor:
            loc["extracted_with"] = extractor

        claim_obj: dict[str, Any] = {
            "id": cid,
            "statement": c["statement"],
            "valence": c["valence"] if c.get("valence") in ("strength", "weakness", "neutral") else "neutral",
            "source_id": sid,
            "locator": loc,
            "verification": {
                "passage_found": "pass",
                "supports": "pass",
                "checked_on": today,
                "checked_by": review_model,
            },
            "data_year": data_year,
        }
        if c.get("historical"):
            claim_obj["historical"] = True
        bucket.append(claim_obj)
        added_ids.append(cid)

        if sid not in existing_sids:
            src_obj: dict[str, Any] = {
                "id": sid,
                "title": src_meta.get("title") or sid,
                "publisher": src_meta.get("publisher") or src_meta.get("journal") or "Europe PMC",
                "tier": int(src_meta.get("tier") or 2),
                "type": src_meta.get("type") or "peer_reviewed",
                "year": _clean_year(src_meta.get("year"), today_year),
                "url": src_meta.get("url") or src_meta.get("text_url") or "",
                "accessed": today,
            }
            if src_meta.get("text_url"):
                src_obj["text_url"] = src_meta["text_url"]
            if src_meta.get("doi"):
                src_obj["doi"] = src_meta["doi"]
            doc["sources"].append(src_obj)
            existing_sids.add(sid)

    if added_ids:
        doc["updated"] = today
        all_cs = [c for cs in doc["sections"].values() for c in cs]
        if all_cs and all(c["verification"]["passage_found"] == "pass" and c["verification"]["supports"] == "pass" for c in all_cs):
            doc["status"] = "verified"
        doc.setdefault("changelog", []).append({
            "date": today,
            "note": f"Vertex AI Gemini run added {len(added_ids)} verified claims from {len(doc['sources'])} sources.",
        })
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path, added_ids


def mark_topic_queue_done(work: Path, item_id: str, branch: str) -> None:
    """Mark a completed queue item as done in config/topics.json on the PR branch."""
    cfg_path = work / "config" / "topics.json"
    if not cfg_path.exists():
        return
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    changed = False
    for q in cfg.get("queue", []):
        if q.get("id") == item_id and q.get("status") != "done":
            q["status"] = "done"
            q["branch"] = branch
            changed = True
    if changed:
        cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _fetch_candidate_source(sourcetext_mod, sid: str, meta: dict[str, Any], log_fn) -> tuple[bool, str, str]:
    """Try ordered source URLs until usable full text (>=400 chars) is cached and indexed."""
    urls: list[str] = []
    for u in [meta.get("text_url"), *(meta.get("fallback_urls") or []), meta.get("url")]:
        if u and u not in urls:
            urls.append(u)
    last_err = "no downloadable URL"
    last_url = urls[0] if urls else ""
    for url in urls:
        last_url = url
        if "eutils.ncbi.nlm.nih.gov" in url:
            time.sleep(0.4)
        try:
            text = sourcetext_mod.fetch(sid, url)
            low = text[:300].lower()
            if len(text) < 400 or "efetchresult" in low or "access denied" in low:
                p = sourcetext_mod.cache_path(sid)
                if p.exists():
                    p.unlink()
                last_err = f"unusable text ({len(text)} chars)"
                continue
            return True, url, ""
        except Exception as exc:
            last_err = str(exc)[:180]
            log_fn("WARNING", "source url fetch failed", source_id=sid, url=url, error=last_err)
    return False, last_url, last_err


class GeminiSession:
    """Thin async/sync wrapper around Vertex AI google-genai with per-model token tracking."""

    def __init__(self, project: str, location: str):
        from google import genai
        from google.genai import types

        self._types = types
        self.client = genai.Client(vertexai=True, project=project, location=location)
        self.usage: dict[str, dict[str, int]] = {}

    def _record(self, model: str, resp: Any) -> None:
        meta = getattr(resp, "usage_metadata", None)
        if not meta:
            return
        u = self.usage.setdefault(model, {"inputTokens": 0, "outputTokens": 0})
        u["inputTokens"] += getattr(meta, "prompt_token_count", 0) or 0
        u["outputTokens"] += getattr(meta, "candidates_token_count", 0) or 0

    def generate_json(self, model: str, prompt: str, temperature: float = 0.1) -> Any:
        cfg = self._types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json",
        )
        resp = self.client.models.generate_content(model=model, contents=prompt, config=cfg)
        self._record(model, resp)
        raw = (resp.text or "").strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
        return json.loads(raw)

    def generate_text(self, model: str, prompt: str, temperature: float = 0.2) -> str:
        cfg = self._types.GenerateContentConfig(temperature=temperature)
        resp = self.client.models.generate_content(model=model, contents=prompt, config=cfg)
        self._record(model, resp)
        return resp.text or ""


async def cold_review_batch(
    session: GeminiSession,
    review_model: str,
    batch: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Stage 3 Isolation Wall: passes ONLY claim_id, statement, and anchored passage."""
    payload = [{"id": b["id"], "statement": b["statement"], "passage": b["passage"]} for b in batch]
    prompt = (
        "You are a cold evidence auditor. For each item, read ONLY the passage and statement.\n"
        "Return JSON array of {\"id\": ..., \"supports\": \"pass\"|\"fail\", \"reason\": \"one line\"}.\n"
        "Fail ANY overstatement, wrong year/as-of omission, wrong subgroup scope, unsupported causation, "
        "or numbers/facts not present in this exact passage.\n\n"
        + json.dumps(payload, ensure_ascii=False)
    )
    return await asyncio.to_thread(session.generate_json, review_model, prompt, 0.0)


async def retry_cold_failures(
    session: GeminiSession,
    draft_model: str,
    review_model: str,
    failed_items: list[tuple[dict[str, Any], str]],
    verify_claims_mod,
    sourcetext_mod,
    sem: asyncio.Semaphore,
    log_fn,
) -> list[dict[str, Any]]:
    """Max 1 retry for cold-failed claims: tighten statement strictly to anchored passage, then re-audit cold."""
    if not failed_items:
        return []

    async def _revise(item: dict[str, Any], reason: str) -> dict[str, Any] | None:
        async with sem:
            prompt = (
                "Revise this single factual claim IN YOUR OWN WORDS (never copy 12+ consecutive words) "
                "so EVERY number, year, country/population scope, and association vs. causal wording is 100% supported "
                "by ONLY the passage below. Fix the auditor objection.\n"
                f"Auditor objection: {reason}\n"
                f"Original statement: {item['statement']}\n"
                f"Passage: {item['passage']}\n"
                'Return JSON {"statement": "...", "keep": true|false}.'
            )
            try:
                res = await asyncio.to_thread(session.generate_json, draft_model, prompt, 0.1)
            except Exception as exc:
                log_fn("WARNING", "stage 3 retry revision failed", source_id=item.get("source_id"), error=str(exc)[:200])
                return None
            if not isinstance(res, dict) or res.get("keep") is False:
                return None
            stmt = str(res.get("statement") or "").strip()
            if not stmt:
                return None
            text = sourcetext_mod.load(item["source_id"]) or item["passage"]
            if verify_claims_mod.copied_run(stmt, text):
                return None
            return {**item, "statement": stmt}

    revised_raw = await asyncio.gather(*(_revise(it, rsn) for it, rsn in failed_items))
    revised = [r for r in revised_raw if r is not None]
    passed: list[dict[str, Any]] = []
    for idx in range(0, len(revised), 20):
        batch = [{"id": f"RETRY-{idx + j + 1:03d}", **c} for j, c in enumerate(revised[idx:idx + 20])]
        try:
            verdicts = await cold_review_batch(session, review_model, batch)
        except Exception as exc:
            log_fn("WARNING", "stage 3 retry cold review failed", model=review_model, error=str(exc)[:200])
            continue
        if isinstance(verdicts, dict):
            verdicts = next((v for v in verdicts.values() if isinstance(v, list)), [])
        by_id = {v["id"]: v for v in verdicts if isinstance(v, dict)}
        for item in batch:
            if by_id.get(item["id"], {}).get("supports") == "pass":
                passed.append(item)
    return passed


def format_veer_check_pr(
    task: dict[str, Any],
    summary: str,
    claims_added: int,
    cold_failed: int,
    blocked_sources: list[dict[str, str]],
    veer_notes: list[str],
    cost_usd: float,
    mtd_usd: float,
    monthly_cap: float,
) -> str:
    """Build the standardized PR 'Veer Check' Digest defined in docs/architecture/autonomous-ops.md."""
    item_id = task.get("iso3") or (task.get("item") or {}).get("id", "unknown")
    blocked_md = "\n".join(f"- `{b['source_id']}`: {b['url']}" for b in blocked_sources) or "- None"
    veer_md = "\n".join(f"- {n}" for n in veer_notes) or "- No brief adjustments suggested."
    return (
        f"## Summary\n"
        f"- **Item:** `{item_id}` ({task['kind']})\n"
        f"- **Short answer:** {summary}\n"
        f"- **Claims & review:** {claims_added} claims processed · {cold_failed} failed initial cold check\n\n"
        f"## Veer Check (Should the next brief change?)\n"
        f"{veer_md}\n\n"
        f"### Blocked / Missing Sources (upload to `gs://<cache>/manual/` if needed)\n"
        f"{blocked_md}\n\n"
        f"## Telemetry\n"
        f"- **Runner:** Vertex AI Gemini (`agent/gemini_runner.py`)\n"
        f"- **Run cost estimate:** ${cost_usd:.4f} · Month-to-date: ${mtd_usd:.2f} / ${monthly_cap:.2f}\n"
    )


async def run_pipeline(work: Path, log_fn, preferred_countries: list[str], budget_usd: float,
                       monthly_cap: float, mtd_spent: float, deadline_ts: float) -> dict[str, Any]:
    """Execute Stage 0 -> Stage 1 -> Stage 2 -> Stage 3 and open/update PR."""
    sys.path.insert(0, str(work / "scripts"))
    import sourcetext  # noqa: E402
    import verify_claims  # noqa: E402

    task = select_work_item(work, preferred_countries)
    if task["kind"] == "none":
        log_fn("INFO", "all queued work is complete; exiting with $0 AI spend")
        return {"status": "complete", "cost_usd": 0.0, "model_usage": {}, "note": "Nothing due"}

    triage_model = os.environ.get("GEMINI_TRIAGE_MODEL", "gemini-3.1-flash-lite")
    draft_model = os.environ.get("GEMINI_DRAFT_MODEL", "gemini-3.8-flash")
    review_model = os.environ.get("GEMINI_REVIEW_MODEL", "gemini-3.1-pro-preview")
    project = os.environ.get("ANTHROPIC_VERTEX_PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
    location = os.environ.get("CLOUD_ML_REGION", "global")
    bucket = os.environ.get("SOURCE_CACHE_BUCKET")
    branch = task["branch"]
    log_fn("INFO", "selected work item", kind=task["kind"], branch=branch,
           countries=task.get("countries", []), mtd_usd=mtd_spent)

    # Checkout working branch cleanly; never reuse a branch whose earlier PR was closed/merged.
    _sh(["git", "fetch", "origin"], cwd=work, check=False)
    open_prs = _open_investigation_prs(work)
    remote_branches = _remote_branches(work)
    resumed_open_pr = branch in open_prs
    if resumed_open_pr and branch in remote_branches:
        _sh(["git", "checkout", "-B", branch, f"origin/{branch}"], cwd=work)
    else:
        if branch in remote_branches:
            branch = f"{branch}-{dt.datetime.now(dt.timezone.utc).strftime('%m%d-%H%M')}"
        _sh(["git", "checkout", "-B", branch], cwd=work)

    # Stage 0: Pull fresh statistics ($0 AI) and warm GCS source/FTS5 cache.
    if task.get("countries"):
        _sh([sys.executable, "scripts/fetch_indicators.py", "--stats-only", *task["countries"]], cwd=work, check=False)
    sync_gcs_cache(work, bucket, "down")

    session = GeminiSession(project=project, location=location)
    blocked_sources: list[dict[str, str]] = []
    claims_added = 0
    cold_failed = 0
    veer_notes: list[str] = []

    # Stage 1: Harvest literature candidates & build FTS5 passage index.
    spec = task.get("spec") or {}
    question = spec.get("question") or f"Health system overview, financing, access, and outcomes for {','.join(task['countries'])}"
    brief_text = ""
    if spec.get("brief") and (work / spec["brief"]).exists():
        brief_text = (work / spec["brief"]).read_text(encoding="utf-8")[:2500]
    qgen_prompt = (
        "Generate JSON {\"epmc_queries\": [...], \"fts_queries\": [...]} to research this question using "
        "Europe PMC open-access literature (append OPEN_ACCESS:Y in each Europe PMC query; include geographic scope "
        f"for {task.get('countries', [])} or OECD/high-income systems; avoid broad medical/COVID queries) and short FTS5 search terms.\n"
        f"Question: {question}\nCountries: {task.get('countries', [])}\nBrief excerpt:\n{brief_text}"
    )
    try:
        qgen = await asyncio.to_thread(session.generate_json, triage_model, qgen_prompt, 0.1)
    except Exception as exc:
        log_fn("WARNING", "stage 1 qgen failed; using fallback queries", model=triage_model, error=str(exc)[:200])
        qgen = {}
    raw_epmc = qgen.get("epmc_queries") if isinstance(qgen, dict) else (qgen if isinstance(qgen, list) else [])
    epmc_queries = [q for q in (_normalize_epmc_query(x) for x in (raw_epmc or [])) if q] or _fallback_epmc_queries(task)
    raw_fts = qgen.get("fts_queries") if isinstance(qgen, dict) else []
    fts_queries = [str(x).strip() for x in (raw_fts or []) if str(x).strip()] or [
        "labor supply productivity GDP",
        "universal coverage health expenditure",
        "preventable hospitalization capacity",
    ]
    log_fn("INFO", "stage 1 queries generated", epmc_queries=epmc_queries[:3], fts_queries=fts_queries[:4])

    seen_epmc: dict[str, dict[str, Any]] = {}
    for eq in epmc_queries[:3]:
        for hit in await asyncio.to_thread(search_europe_pmc, eq, 6, log_fn):
            seen_epmc.setdefault(hit["source_id"], hit)
    if not seen_epmc:
        fb_queries = _fallback_epmc_queries(task)
        log_fn("WARNING", "primary epmc queries returned 0 hits; trying fallback queries",
               primary_queries=epmc_queries[:3], fallback_queries=fb_queries)
        for eq in fb_queries:
            for hit in await asyncio.to_thread(search_europe_pmc, eq, 6, log_fn):
                seen_epmc.setdefault(hit["source_id"], hit)
    if not seen_epmc:
        ncbi_queries = list(dict.fromkeys([*epmc_queries[:2], *_fallback_epmc_queries(task)]))[:3]
        log_fn("WARNING", "europe pmc yielded 0 hits; falling back to NCBI PMC E-utilities",
               ncbi_queries=ncbi_queries)
        for nq in ncbi_queries:
            await asyncio.sleep(0.4)
            for hit in await asyncio.to_thread(search_ncbi_pmc, nq, 6, log_fn):
                seen_epmc.setdefault(hit["source_id"], hit)
    epmc_hits = list(seen_epmc.values())[:12]

    chosen_ids: list[str] = []
    if epmc_hits:
        triage_prompt = (
            "Select up to 8 most authoritative source_ids that directly answer the question for the target countries "
            f"{task.get('countries', [])} or OECD/high-income peers with 2016+ empirical/modeled data.\n"
            "STRICTLY EXCLUDE studies focused primarily on countries outside that scope (e.g., Ethiopia, Iran, rural China, Brazil, India) "
            "or unrelated clinical COVID-19 distress surveys.\n"
            "Return JSON {\"picks\": [{\"source_id\": ...}]}.\n"
            f"Question: {question}\nCandidates: {json.dumps(epmc_hits)}"
        )
        try:
            triage = await asyncio.to_thread(session.generate_json, triage_model, triage_prompt, 0.1)
        except Exception as exc:
            log_fn("WARNING", "stage 1 triage failed; using top hits", model=triage_model, error=str(exc)[:200])
            triage = {}
        picks = triage.get("picks") if isinstance(triage, dict) else None
        chosen_ids = [p.get("source_id") for p in (picks or []) if p.get("source_id") in seen_epmc][:8]
    if not chosen_ids:
        chosen_ids = [h["source_id"] for h in epmc_hits[:8]]
    candidate_ids = chosen_ids + [h["source_id"] for h in epmc_hits if h["source_id"] not in chosen_ids]
    log_fn("INFO", "europe pmc triage complete", hit_count=len(epmc_hits), chosen_ids=chosen_ids)

    indexed_sources: list[dict[str, Any]] = []
    known_sources = _load_known_sources(work)
    cached_hits = await asyncio.to_thread(
        _cached_relevant_sources, work, sourcetext, fts_queries, known_sources, set(), 4
    )
    indexed_sources.extend(cached_hits)
    for sid in candidate_ids[:14]:
        if len(indexed_sources) >= 8 + len(cached_hits):
            break
        meta = seen_epmc[sid]
        ok, used_url, err = await asyncio.to_thread(_fetch_candidate_source, sourcetext, sid, meta, log_fn)
        if not ok:
            blocked_sources.append({"source_id": sid, "url": used_url, "error": err[:140]})
            continue
        seen_offsets: set[tuple[int, int]] = set()
        hits: list[dict[str, Any]] = []
        for q in fts_queries[:4]:
            for h in sourcetext.search(sid, q, limit=3):
                key = (h["char_start"], h["char_end"])
                if key not in seen_offsets:
                    seen_offsets.add(key)
                    hits.append(h)
        if not hits:
            hits = sourcetext.search(sid, "", limit=4)
        indexed_sources.append({**meta, "hits": hits[:8]})
    log_fn("INFO", "stage 1 indexing finished", indexed_count=len(indexed_sources),
           cached_count=len(cached_hits), blocked_count=len(blocked_sources),
           indexed_ids=[s["source_id"] for s in indexed_sources])

    # Stage 2: Async Flash drafting from compact ~1.5 KB FTS5 snippets.
    sem = asyncio.Semaphore(6)
    allowed_secs = sorted(set(task.get("countries") or []) | {"cross_country"})
    min_fresh_year = dt.date.today().year - 10

    async def draft_from_source(src: dict[str, Any]) -> list[dict[str, Any]]:
        if not src["hits"] or dt.datetime.now(dt.timezone.utc).timestamp() > deadline_ts:
            return []
        async with sem:
            prompt = (
                "Draft up to 4 concise factual claims IN YOUR OWN WORDS (never copy 12+ consecutive words) "
                "from ONLY these indexed passages. Requirements for every claim:\n"
                f"1. Prioritize THIS study/report's own measured or modeled results with data_year >= {min_fresh_year} "
                "(skip pre-" + str(min_fresh_year) + " baseline stats unless essential history).\n"
                "2. State exact country/population scope, year, subgroup, and whether measured or modeled; "
                "never overclaim causation or cite numbers absent from exact_quote.\n"
                "Return JSON array of "
                f"{{\"section\": one of {allowed_secs}, \"statement\": ..., "
                "\"valence\": \"strength\"|\"weakness\"|\"neutral\", "
                "\"data_year\": <int|str>, \"exact_quote\": \"verbatim substring from one passage (40 to 1400 chars)\"}}.\n"
                f"Question: {question}\nSource title: {src.get('title', '')}\n"
                f"Passages: {json.dumps(src['hits'], ensure_ascii=False)}"
            )
            try:
                drafts = await asyncio.to_thread(session.generate_json, draft_model, prompt, 0.1)
            except Exception as exc:
                log_fn("WARNING", "stage 2 draft failed", source_id=src["source_id"], model=draft_model, error=str(exc)[:200])
                return []
            if isinstance(drafts, dict):
                drafts = next((v for v in drafts.values() if isinstance(v, list)), [])
            anchored = []
            text = sourcetext.load(src["source_id"]) or ""
            for d in drafts if isinstance(drafts, list) else []:
                quote = d.get("exact_quote", "")
                if not quote or len(quote) > 1500 or verify_claims.copied_run(d.get("statement", ""), text):
                    continue
                try:
                    loc = sourcetext.locate(text, quote)
                    anchored.append({**d, "source_id": src["source_id"], "locator": loc,
                                     "passage": text[loc["char_start"]:loc["char_end"]]})
                except ValueError:
                    continue
            return anchored

    draft_lists = await asyncio.gather(*(draft_from_source(s) for s in indexed_sources))
    anchored_claims = [c for sub in draft_lists for c in sub]
    claims_added = len(anchored_claims)
    log_fn("INFO", "stage 2 drafting finished", anchored_claims=claims_added)

    # Stage 3: Isolated Cold Support Review in 20-claim batches (no drafting notes), max 1 retry.
    verified_claims = []
    retry_queue: list[tuple[dict[str, Any], str]] = []
    for idx in range(0, len(anchored_claims), 20):
        batch = [{"id": f"DRAFT-{idx + j + 1:03d}", **c} for j, c in enumerate(anchored_claims[idx:idx + 20])]
        try:
            verdicts = await cold_review_batch(session, review_model, batch)
        except Exception as exc:
            log_fn("WARNING", "stage 3 cold review failed", model=review_model, error=str(exc)[:200])
            cold_failed += len(batch)
            continue
        if isinstance(verdicts, dict):
            verdicts = next((v for v in verdicts.values() if isinstance(v, list)), [])
        by_id = {v["id"]: v for v in verdicts if isinstance(v, dict)}
        for item in batch:
            v = by_id.get(item["id"], {})
            if v.get("supports") == "pass":
                verified_claims.append(item)
            else:
                cold_failed += 1
                retry_queue.append((item, str(v.get("reason") or "unsupported by passage")))

    recovered_claims: list[dict[str, Any]] = []
    if retry_queue and dt.datetime.now(dt.timezone.utc).timestamp() <= deadline_ts:
        log_fn("INFO", "stage 3 retrying failed claims", initial_failed=len(retry_queue),
               sample_reasons=[r[:120] for _, r in retry_queue[:4]])
        recovered_claims = await retry_cold_failures(
            session, draft_model, review_model, retry_queue, verify_claims, sourcetext, sem, log_fn
        )
        verified_claims.extend(recovered_claims)

    persisted_ids: list[str] = []
    persist_stats: dict[str, int] = {}
    if task["kind"] in ("topic", "investigation") and verified_claims:
        topic_path, persisted_ids = persist_topic_claims(
            work, task, indexed_sources, verified_claims, review_model, stats=persist_stats
        )
        if persisted_ids and task.get("item", {}).get("id"):
            mark_topic_queue_done(work, task["item"]["id"], branch)
        if task["kind"] == "investigation" and persisted_ids and spec.get("report"):
            doc = json.loads(topic_path.read_text(encoding="utf-8"))
            all_claims = {c["id"]: c["statement"] for cs in doc["sections"].values() for c in cs}
            rep_prompt = (
                f"Write a markdown investigation report with YAML front matter keys title, label, date, track, summary.\n"
                f"Title: {spec.get('title')}\nLabel: {spec.get('label')}\nDate: {dt.date.today().isoformat()}\n"
                f"Track: {spec.get('track')}\n"
                "Every factual statement MUST cite an allowed [[claim id]] verbatim from the verified claims below; "
                "use 'pre-paid' or 'without point-of-care copays' rather than 'free' or 'at no cost'; "
                "include short answer, key findings, the four lenses (Patients, Doctors and health workers, Companies, Countries and taxpayers), and evidence gaps.\n"
                f"Allowed claims: {json.dumps(all_claims, ensure_ascii=False)}"
            )
            try:
                rep_md = await asyncio.to_thread(session.generate_text, draft_model, rep_prompt, 0.2)
                rep_md = re.sub(r"\[\[([^\]]+)\]\]", lambda m: m.group(0) if m.group(1) in all_claims else "", rep_md)
                rep_file = work / spec["report"]
                rep_file.parent.mkdir(parents=True, exist_ok=True)
                rep_file.write_text(rep_md.strip() + "\n", encoding="utf-8")
            except Exception as exc:
                log_fn("WARNING", "stage 3 report synthesis failed", model=draft_model, error=str(exc)[:200])
    log_fn("INFO", "stage 3 finished", verified_count=len(verified_claims),
           recovered_count=len(recovered_claims), cold_failed=cold_failed,
           persisted_count=len(persisted_ids), persist_drops=persist_stats)

    if blocked_sources:
        veer_notes.append(f"{len(blocked_sources)} source(s) refused automated download; review or drop PDFs into GCS `manual/`.")
    if not persisted_ids:
        veer_notes.append("No new claims passed cold verification on this pass; consider adjusting FTS5 queries or brief scope.")

    # Persist cache & validate repo invariants before pushing.
    sync_gcs_cache(work, bucket, "up")
    val_res = _sh([sys.executable, "scripts/validate.py"], cwd=work, check=False)
    ver_res = _sh([sys.executable, "scripts/verify_claims.py", "--check"], cwd=work, check=False)
    if val_res.returncode != 0 or ver_res.returncode != 0:
        log_fn("WARNING", "post-run validation issue", validate_rc=val_res.returncode,
               verify_rc=ver_res.returncode, validate_err=val_res.stderr[:200], verify_err=ver_res.stderr[:200])

    cost_usd = estimate_cost_usd(session.usage)
    summary = f"Processed {len(indexed_sources)} indexed sources; persisted {len(persisted_ids)}/{claims_added} cold-verified claims."
    pr_body = format_veer_check_pr(
        task=task, summary=summary, claims_added=claims_added, cold_failed=cold_failed,
        blocked_sources=blocked_sources, veer_notes=veer_notes, cost_usd=cost_usd,
        mtd_usd=mtd_spent + cost_usd, monthly_cap=monthly_cap,
    )

    status_res = _sh(["git", "status", "--porcelain"], cwd=work)
    if status_res.stdout.strip():
        _sh(["git", "add", "data/", "config/", "docs/"], cwd=work, check=False)
        commit_res = _sh(["git", "-c", "user.name=Atlas Runner", "-c", "user.email=noreply@johnbojanski.com",
                          "commit", "-m", f"atlas: {task['kind']} run ({branch})"], cwd=work, check=False)
        push_cmd = ["git", "push", "-u", "origin", branch] if resumed_open_pr else ["git", "push", "--force-with-lease", "-u", "origin", branch]
        push_res = _sh(push_cmd, cwd=work, check=False)
        if push_res.returncode != 0:
            log_fn("ERROR", "git push failed; skipping pr creation", branch=branch,
                   commit_rc=commit_res.returncode, push_rc=push_res.returncode, push_err=push_res.stderr[:240])
        else:
            if resumed_open_pr:
                pr_res = _sh(["gh", "pr", "edit", branch, "--body", pr_body], cwd=work, check=False)
            else:
                pr_res = _sh(["gh", "pr", "create", "--base", "main", "--head", branch,
                              "--title", f"atlas: {task['kind']} ({branch})", "--body", pr_body], cwd=work, check=False)
            auto_rc = None
            if pr_res.returncode == 0 and persisted_ids and val_res.returncode == 0 and ver_res.returncode == 0:
                auto_res = _sh(["gh", "pr", "merge", "--auto", "--squash", "--delete-branch", branch], cwd=work, check=False)
                auto_rc = auto_res.returncode
            log_fn("INFO" if push_res.returncode == 0 and pr_res.returncode == 0 else "WARNING", "git and pr publish",
                   branch=branch, commit_rc=commit_res.returncode, push_rc=push_res.returncode,
                   pr_rc=pr_res.returncode, auto_merge_rc=auto_rc, pr_out=(pr_res.stdout or pr_res.stderr)[:200])

    return {"status": "ok", "cost_usd": cost_usd, "model_usage": session.usage, "note": summary}
