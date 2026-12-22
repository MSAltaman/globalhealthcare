# Global Healthcare Atlas

A verified, country-by-country comparison of **55** health systems alongside **15** US reform investigations, **13** published synthesis reports, **UCA — Universal Care for All** (`/plan`, grounded in Atlas evidence), and a read-only **Ask the Atlas** advocacy chatbot grounded in **5,647** cold-verified claims.

Every statement on the site is tied to a primary source and exact normalized character offsets, passing two checks before publication:

1. **Code check (`scripts/verify_claims.py --check`)** — verifies the SHA-256 fingerprint of the supporting passage still matches unchanged and rejects `12+` consecutive copied words.
2. **Cold isolation review (`verification.supports`)** — a separate reviewer reads only `{claim_id, statement, passage}` and confirms the passage supports the statement as written.

Official statistics (`1,790` indicator series) come straight from World Bank WDI, WHO GHO, OECD Health Statistics (including System of Health Accounts), and Eurostat APIs (`scripts/fetch_indicators.py`).

## Architecture & Operations Docs

- [System Design & Lineage](docs/architecture/system-design.md) — End-to-end Mermaid diagram, 5-layer provenance contract, Vertex Gemini research pipeline, `atlas-chat` Cloud Run chatbot, and CodeRabbit PR governance.
- [Autonomous Operations & Governance](docs/architecture/autonomous-ops.md) — Scheduled weekly crons (`research-agent` & `indicators.yml`), **CodeRabbit** inline code review + built-in security scanners (`gitleaks`, `trivy`, `checkov`, `semgrep`, `osvScanner`, `actionlint`, `zizmor`, `ruff`), Veer Check digests, and GCS spend caps.
- [Frontend & Visual Architecture](docs/architecture/site-components.md) — Unified dark-navy shell across `site/index.html`, `site/plan.html` (`UCA — Universal Care for All`), and `site/architecture.html`.

## Run Checks Locally

```bash
pip install -r requirements.txt
python scripts/build_site_data.py
python scripts/validate.py
python scripts/verify_claims.py --check
python -m pytest -q tests --ignore=tests/browser
```

To run the full browser smoke suite (`tests/browser/test_smoke.py`), install Playwright Chromium (`pip install playwright && python -m playwright install chromium`) and run `python -m pytest -q tests/browser`.

## How It Runs in Production (GCP + GitHub)

- **Weekly Maintenance Crons:**
  - `research-agent` Cloud Run job (`3 2 * * 0` America/Chicago, Vertex AI Gemini `Flash-Lite` → `Flash` → isolated `Pro` cold wall, `$4/run`, `$15/mo` cap).
  - `.github/workflows/indicators.yml` (`17 6 * * 1` UTC, `$0` Python refresh of official indicators and composite scores).
- **PR Code Review & Security (`CodeRabbit` + CI):** Every pull request is reviewed inline by the **CodeRabbit** GitHub App (code review + built-in security/IaC/secret checks, paired with Antigravity `coderabbit_coderabbit` MCP tools) alongside `site.yml` and `chat.yml` automated checks and 7-day Firebase preview links.
- **Advocacy Chatbot (`chatbot/`):** Scale-to-zero Cloud Run service (`atlas-chat`) serving compiled SQLite FTS5 (`atlas_chat.db`) behind PoW/Origin/rate guardrails, Vertex Gemini synthesis, bounded 10-year Europe PMC counterargument checks, and `$10 + $4/mo` budget caps.
- **How We Deliver:** Compiled static bundle on Firebase CDN (`https://healthcare.johnbojanski.com/`, staging at `https://healthcare-atlas-staging.web.app`), BigQuery datasets (`atlas_ci`, `atlas_staging`, `atlas`), standalone **UCA — Universal Care for All (`/plan`)**, and gated `production` promotion.
