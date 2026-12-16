# Global Healthcare Atlas — System Design & Data-Point Lineage

**Status:** Target Architecture (Phase 1 Cutover Spec)  
**Scope:** End-to-end research pipeline, strict data-point provenance, pre-LLM indexing, and GCP infrastructure.

---

## 1. Core Architectural Principle

Every posted number, year, chart bar, highlight, and prose statement on the site traces mechanically to either:
1. A deterministic API series (`scripts/fetch_indicators.py`, `scripts/fetch_drug_prices.py`, `scripts/score.py`), or
2. A dual-verified claim (`data/countries/*.json`, `data/topics/*.json`) anchored to a normalized primary source passage via SHA-256 fingerprint and cold-reviewed in isolation.

Autonomy lives in **deterministic Python and CI orchestration**, not in multi-tier LLM hierarchies. LLMs only perform tasks that genuinely require language understanding: query triage, faithful paraphrasing from compact retrieved passages, isolated cold support verification, and report synthesis.

---

## 2. Five-Layer Data-Point Provenance Contract

All upcoming features (Track B `#7–#9`, Track A 13-part Blueprint, and the 4-Stakeholder Equity Simulator) must preserve these invariants enforced in `scripts/validate.py`, `scripts/verify_claims.py`, and `tests/test_scripts.py`:

1. **Schema strictness (`schema/country.schema.json`, `schema/topic.schema.json`):**
   - `additionalProperties: false` on profiles, topics, claims, and locators.
   - Every claim requires `id`, `statement`, `source_id`, `locator` (`page`/`section`/`table`/`figure` + `char_start`/`char_end`/`passage_sha256` + `extracted_with`), and `verification`.
2. **Code-checked passage fidelity (`scripts/verify_claims.py`):**
   - Re-computes SHA-256 over normalized `.cache/sources/<source_id>.txt[char_start:char_end]`.
   - Rejects any statement sharing `12+` consecutive words with its source (`COPY_RUN_WORDS = 12`).
   - Enforces identical `pypdf` and `beautifulsoup4` versions across `requirements.txt` and `agent/requirements.txt` (`test_requirements_pinned_and_identical_everywhere`).
3. **Source & freshness governance (`scripts/validate.py`):**
   - Tier-4 sources can never be the sole support for a claim.
   - `us_lessons` claims require Tier 1–3 sources.
   - Data older than `10` years (`MAX_DATA_AGE`) fails unless explicitly marked `"historical": true`.
4. **Cold isolation review (`verification.supports`):**
   - The reviewer receives **only** `{claim_id, statement, passage}` from `anchor.py --show`. Drafting notes, search history, and earlier reasoning are never passed across the isolation wall.
   - Maximum one rewrite per failed claim; a claim that fails twice is deleted.
5. **UI & Report Binding (`tests/test_scripts.py`):**
   - Every `[[claim id]]` in `docs/research/*.md` is validated by `check_report()` in `validate.py`.
   - Every adoption year in `config/uhc_years.json` must appear inside its cited verified claim (`test_uhc_years_rest_on_verified_claims`).
   - Every Track B highlight and chart bar in `config/research_plan.json` must resolve to an existing indicator value, reference baseline, or verified claim containing that exact figure (`test_research_highlights_rest_on_verified_claims`, `test_research_charts_rest_on_verified_claims`).

---

## 3. Three-Stage Research Pipeline (Replacing Monolithic `claude -p`)

| Stage | Engine / Model | Inputs | Outputs | Cost Control |
| :--- | :--- | :--- | :--- | :--- |
| **0. Pre-Flight & Indexing** | Python (`run.py`, `fetch_indicators.py`, `sourcetext.py`, Playwright fallback, SQLite FTS5 / DuckDB) | `config/topics.json`, `config/countries.json`, GCS `ledger/` & `cache/` | Refreshed indicators, cached source `.txt`, FTS5/DuckDB paragraph index (`~1.5 KB` hits + exact offsets) | **$0 AI tokens**. Eliminates full-PDF scanning in LLM context. |
| **1. Harvester Triage** | Vertex AI `Gemini Flash-Lite` | Research brief questions + candidate metadata from Europe PMC / PubMed / OECD | Ranked source list + targeted search queries for FTS5 index | Low input/output volume (`~$0.015/run`). |
| **2. Sharded Drafting & Anchoring** | Vertex AI `Gemini Flash` (`asyncio` fan-out across slices) | Brief + top 3–5 FTS5-retrieved passages (`~1.5 KB` each) | Paraphrased claims anchored via `anchor.py` + checked by `verify_claims.py` + `validate.py` | Stateless calls prevent multi-turn context snowballs (`~$0.18–$0.37/run`). |
| **3. Cold Review & Synthesis** | Vertex AI `Gemini Pro` (or `Opus 5.5` via secret if benchmark requires) | **Cold check:** `{id, statement, passage}` only (20-claim batches). **Synthesis:** Verified `[[claim id]]`s only | `supports: pass/fail`, updated `docs/research/*.md`, PR `"Veer Check"` Digest | Small payloads (`~$0.21–$0.28/run`). Optional Vertex Batch API for 50% discount. |

### 403-Blocked Public Sources
When `sourcetext.py fetch` receives HTTP 403 or JS-challenge HTML from public sites (e.g., `cbo.gov`, `commonwealthfund.org`, FTC):
1. `sourcetext.py` invokes a headless Chromium fallback (Playwright, installed in `agent/Dockerfile`) for standard public PDFs/pages—never attempting to bypass CAPTCHAs or paywalls.
2. If gated by a CAPTCHA or login, `run.py` skips the source, records its title/URL in the PR body, and checks `gs://<project>-source-cache/manual/<source_id>.pdf` on subsequent runs so an operator can upload the official PDF from any browser without using a Mac.

---

## 4. Infrastructure Consolidation (GCP + GitHub)

* **Keep & Extend (`infra/terraform/`):**
  * **GitHub Actions + WIF:** Keyless authentication to `healthcare-atlas-staging` and `healthcare-atlas-prod`. Public repo runners handle CI checks and weekly `$0` indicator refreshes (`fetch_indicators.py --stats-only`).
  * **BigQuery (`atlas_ci`, `atlas_staging`, `atlas`):** Extend `scripts/load_bigquery.py` to ingest `data/topics/*.json` (`topic_claims`, `topic_sources`) and Track B stakeholder equity metrics alongside country tables.
  * **Firebase Hosting + Cloud DNS:** Static edge CDN for PR previews (`7d`), `healthcare-atlas-staging.web.app`, and `healthcare.johnbojanski.com`.
* **Retire:** Legacy Azure Bicep definitions (`infra/*.bicep`, `infra/params/`, `infra/site-only/`) once confirmed unused.
