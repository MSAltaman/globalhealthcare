# Global Healthcare Atlas — Live Production Architecture & Data Lineage

**Status:** Live Production Architecture (December 2026)  
**Scope:** End-to-end research pipeline, strict data-point provenance, pre-LLM FTS5 indexing, CodeRabbit PR governance & security analysis, UCA (Universal Care for All) whitepaper delivery, Ask the Atlas advocacy chatbot, and GCP/Firebase infrastructure.

---

## 1. End-to-End Architecture Diagram

```mermaid
flowchart LR
  subgraph Sources["1 · Primary Sources & Scheduled Automation ($0 Pre-Flight)"]
    CRON_RES["Cloud Scheduler (3 2 * * 0 CT)<br/>Cloud Run: research-agent<br/>Vertex AI Gemini + Playwright 403"]
    CRON_STATS["GitHub Actions (17 6 * * 1 UTC)<br/>indicators.yml ($0 Python)<br/>WB / WHO / OECD / Eurostat"]
    MANUAL["GCS manual/<br/>CAPTCHA-gated PDFs"]
  end

  subgraph Verify["2 · Cold Verification Wall & Code Gates"]
    FTS["SQLite FTS5 / DuckDB<br/>~1.5 KB passage hits"]
    GATES["Deterministic Gates<br/>validate.py · verify_claims.py<br/>SHA-256 · <12w · 10-yr"]
    COLD["Isolated Cold Review<br/>Vertex Gemini Pro<br/>(passage vs. statement only)"]
  end

  subgraph PRGate["3 · Pull Request & Inline CodeRabbit Governance"]
    PR["GitHub Pull Request"]
    CR_PR["CodeRabbit GitHub App + MCP<br/>AI Code Review · Gitleaks · Trivy<br/>Checkov · Semgrep · OSV · actionlint"]
    CI_SITE["site.yml CI<br/>pytest · BigQuery atlas_ci<br/>Chromium Playwright · 7d Preview"]
    CI_CHAT["chat.yml CI<br/>Compile atlas_chat.db (FTS5)<br/>DRY_RUN=1 smoke test"]
  end

  subgraph Live["4 · Staging -> Human Prod Gate -> Live Production"]
    STAGING["Staging Auto-Deploy<br/>healthcare-atlas-staging.web.app<br/>BigQuery atlas_staging · atlas-chat"]
    HUMAN{{"Human Production<br/>Approval Gate"}}
    PROD["healthcare.johnbojanski.com<br/>55 countries · UCA /plan PDF<br/>BigQuery atlas"]
    CHAT["Ask the Atlas (Cloud Run)<br/>Flash-Lite Firewall + Europe PMC<br/>Flash Synthesis ($10+$4/mo cap)"]
  end

  CRON_RES --> FTS
  MANUAL --> FTS
  CRON_STATS --> GATES
  FTS --> GATES --> COLD --> PR
  PR --> CR_PR
  PR --> CI_SITE --> STAGING
  PR --> CI_CHAT --> STAGING
  CR_PR -.->|inline review & autofix| PR
  STAGING --> HUMAN
  HUMAN -->|approved| PROD
  HUMAN -->|approved| CHAT
  CHAT -.->|Flagged counterarguments ≤5/day| PR
```

---

## 2. Core Architectural Principle

Every posted number, year, chart bar, highlight, and prose statement on the site traces mechanically to either:
1. A deterministic API series (`scripts/fetch_indicators.py`, `scripts/fetch_drug_prices.py`, `scripts/score.py`), or
2. A dual-verified claim (`data/countries/*.json`, `data/topics/*.json`) anchored to a normalized primary source passage via SHA-256 fingerprint and cold-reviewed in isolation (`5,647` verified claims across `55` country profiles and `15` topic studies as of December 2026).

Autonomy lives in **deterministic Python and CI orchestration**, not in multi-tier LLM hierarchies. LLMs only perform tasks that genuinely require language understanding: query triage, faithful paraphrasing from compact retrieved passages, isolated cold support verification, report synthesis, and grounded visitor Q&A.

---

## 3. Five-Layer Data-Point Provenance Contract

All features (`site/index.html`, `site/plan.html`, Track B reports, and `chatbot/build_index.py`) preserve these invariants enforced in `scripts/validate.py`, `scripts/verify_claims.py`, and `tests/test_scripts.py`:

1. **Schema strictness (`schema/country.schema.json`, `schema/topic.schema.json`):**
   - `additionalProperties: false` on profiles, topics, claims, and locators.
   - Every claim requires `id`, `statement`, `source_id`, `locator` (`page`/`section`/`table`/`figure` + `char_start`/`char_end`/`passage_sha256` + `extracted_with`), and `verification`.
2. **Code-checked passage fidelity (`scripts/verify_claims.py`):**
   - Re-computes SHA-256 over normalized `.cache/sources/<source_id>.txt[char_start:char_end]`.
   - Rejects any statement sharing `12+` consecutive words with its source (`COPY_RUN_WORDS = 12`).
   - Enforces identical `pypdf` and `beautifulsoup4` versions across `requirements.txt` and `agent/requirements.txt`.
3. **Source & freshness governance (`scripts/validate.py`):**
   - Tier-4 sources can never be the sole support for a claim.
   - `us_lessons` claims require Tier 1–3 sources.
   - Data older than `10` years (`MAX_DATA_AGE`) fails unless explicitly marked `"historical": true`.
4. **Cold isolation review (`verification.supports`):**
   - The reviewer receives **only** `{claim_id, statement, passage}` from `anchor.py --show`. Drafting notes, search history, and earlier reasoning are never passed across the isolation wall.
   - Maximum one rewrite per failed claim; a claim that fails twice is deleted.
5. **UI & Report Binding (`tests/test_scripts.py` + `tests/browser/test_smoke.py`):**
   - Every `[[claim id]]` in `docs/research/*.md` (`13` reports) is validated by `check_report()` in `validate.py`.
   - Track B highlights, UHC years, and comparative tables bind directly to verified claims and indicators, and Chromium Playwright tests verify desktop (`1280px`) and mobile (`390px`) layouts across `index.html`, `plan.html`, and `architecture.html`.

---

## 4. Subsystems in Production (GCP + GitHub)

* **Research Agent (`agent/gemini_runner.py` on Cloud Run Job):**
  * **Stage 0 (`$0` Python):** Queue check, `fetch_indicators.py`, GCS cache warming, and SQLite FTS5/DuckDB passage indexing (`~1.5 KB` snippets).
  * **Stage 1 (`gemini-3.1-flash-lite` + Playwright):** Triage and headless Chromium fallback for public non-CAPTCHA HTTP `403` PDFs (CAPTCHA URLs route to `gs://<project>-source-cache/manual/`).
  * **Stage 2 (`gemini-3.8-flash` async):** Parallel drafting with `anchor.py` SHA-256 offsets + `validate.py` / `verify_claims.py`.
  * **Stage 3 (`gemini-3.1-pro`):** Isolated cold check + Track B report synthesis + PR `"Veer Check"` digest.
* **Ask the Atlas Advocacy Chatbot (`chatbot/` on Cloud Run Service `atlas-chat`):**
  * Compiles verified data into read-only SQLite FTS5 `atlas_chat.db` inside `chatbot/Dockerfile` (`55` countries, `5,647` claims, `115` report sections, `1,790` indicators).
  * Defended by `$0` deterministic input/injection guards (`900` chars), HMAC-SHA256 PoW challenges, strict `Origin` checks, IP/session rate limits (`8/min`, `40/hr`, `25/session`), `gemini-3.1-flash-lite` topic firewall + context-resolved query rewriting, bounded `10`-year Europe PMC counterargument checks (`$4/mo`, `300/mo`), `gemini-3.8-flash` conversational synthesis (`$10/mo`), `$0` retrieval-only fallback, and `FlagNotifier` author alerts (`<=5/day`).
* **CodeRabbit PR Code Review & Security Governance:**
  * Active across `MSAltaman/globalhealthcare` on GitHub PRs (`auto_review: true`, `auto_incremental_review: true`) and connected inside Antigravity via the `coderabbit_coderabbit` MCP server (`autofix`, `coderabbit-secure`, `coderabbit-config`).
  * Runs built-in static analysis, secret scanning, container, workflow, and Terraform security scanners (`gitleaks`, `trufflehog`, `trivy`, `checkov`, `tflint`, `opengrep`, `semgrep`, `osvScanner`, `actionlint`, `zizmor`, `ruff`, `hadolint`) inline alongside GitHub Actions PR checks.
* **Data Warehouse & Static Edge Delivery (`infra/terraform/` + `.github/workflows/`):**
  * **GitHub Actions + Keyless WIF:** Runs `site.yml`, `chat.yml`, `agent.yml`, `indicators.yml`, and `terraform.yml`.
  * **BigQuery (`atlas_ci`, `atlas_staging`, `atlas`):** Automated warehouse reloads via `scripts/load_bigquery.py`.
  * **Firebase Hosting:** Static CDN for 7-day PR previews, `healthcare-atlas-staging.web.app`, and `healthcare.johnbojanski.com` (including `#plan` and standalone printable `plan.html`).
