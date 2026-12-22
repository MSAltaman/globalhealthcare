# Autonomous Cloud Operations, CodeRabbit Governance & Cost Control

**Goal:** 100% Mac-free execution in GitHub Actions and Google Cloud Run with inline code review, automated security scanning, strict cost caps, and human approval before any production rollout.

---

## 1. Scheduled & Event-Driven Execution

Autonomous workflows never require a local laptop to stay online and never promote to production without approval:

1. **Weekly Research Agent (`research-agent` Cloud Run Job, `3 2 * * 0` America/Chicago):**
   - Configured in `infra/terraform/envs/prod/terraform.tfvars` (`research_model_provider = "vertex_gemini"`).
   - Runs Stage 0–3 in GCP (`$4/run` cap, `$15/mo` monthly cap) and can be triggered on demand via `.github/workflows/agent.yml`.
   - Stops cleanly and opens a PR with a `"Veer Check"` digest rather than auto-chaining dependent Track B briefs without review.
2. **Weekly `$0` Official Statistics Refresh (`.github/workflows/indicators.yml`, `17 6 * * 1` UTC):**
   - Pulls World Bank, WHO, OECD, and Eurostat indicators purely in Python (`fetch_indicators.py --stats-only`, `score.py`, `validate.py`, `verify_claims.py --check`) and opens a PR only when numbers or composite ranks change.
3. **Advocacy Chatbot Service (`.github/workflows/chat.yml`):**
   - Compiles `atlas_chat.db` inside `chatbot/Dockerfile`, runs `DRY_RUN=1` on PRs, auto-deploys staging `atlas-chat`, and waits in GitHub's `production` environment for explicit approval.
4. **Site, BigQuery & Terraform Workflows (`site.yml`, `terraform.yml`):**
   - `site.yml` runs unit tests, schema/claim checks, BigQuery `atlas_ci` dry-run & loads, Chromium Playwright smoke tests (`tests/browser/test_smoke.py`), PR preview deploys, `staging` auto-deploys, and gated `production` promotion.

---

## 2. Inline Code Review & Security Assessment (CodeRabbit)

Every pull request opened on `MSAltaman/globalhealthcare` (whether human-authored or created by `research-agent` / `indicators.yml`) passes through **CodeRabbit** alongside GitHub Actions CI:

```mermaid
flowchart LR
  PR["Open / Update PR"] --> CR["CodeRabbit Auto-Review<br/>Line-by-line diff + AI slop detection"]
  PR --> SEC["CodeRabbit Built-In Scanners<br/>Secrets: gitleaks · trufflehog<br/>Containers & Python: trivy · osvScanner · semgrep · ruff · hadolint<br/>IaC & CI: checkov · tflint · actionlint · zizmor"]
  PR --> GHA["GitHub Actions (site.yml / chat.yml)<br/>pytest · validate.py · verify_claims.py · Playwright"]
  CR --> MERGE["Human PR Review & Squash Merge"]
  SEC --> MERGE
  GHA --> MERGE
```

- **Hosted Repository Connection:** `MSAltaman/globalhealthcare` is linked under the `MSAltaman` CodeRabbit organization (`auto_review: true`, `profile: chill`, `enable_free_tier: true`). On the open-source free tier with fewer than `10` GitHub stars, CodeRabbit posts an opt-in **Trigger review** checkbox / `@coderabbitai review` prompt rather than running unprompted on every commit unless upgraded or manually triggered.
- **Default Security & Static Coverage:** Active defaults enable `gitleaks`, `trufflehog`, `trivy`, `checkov`, `tflint`, `opengrep`, `semgrep`, `osvScanner`, `actionlint`, `zizmor`, `ruff`, `hadolint`, `eslint`, and `ast-grep`. Note that under default settings `fail_commit_status` is `false` (advisory PR feedback) unless hardened via `.coderabbit.yaml` or additional GitHub Actions security jobs.
- **Antigravity IDE Workflows:** Authenticated via `coderabbit_coderabbit` MCP for PR autofix planning (`autofix`), Deep Scan triage (`coderabbit-secure`), and configuration validation (`coderabbit-config`, which uses the local CodeRabbit CLI when installed).

---

## 3. Standardized PR "Veer Check" Digest

Every autonomous Cloud Run research PR begins with a structured digest:

```markdown
## Summary
- **Item:** <country ISO3 or topic/investigation id>
- **Short answer / findings:** <2-3 sentence synthesis>
- **Claims & sources:** <added / verified / dropped in cold review>

## Veer Check (Should the next brief change?)
- **Surprises or assumption tensions:** <findings that challenge `builds_on` reports>
- **Blocked or missing evidence:** <403/CAPTCHA URLs for optional `manual/` upload>
- **Recommended next brief adjustment:** <specific edits before running next item>

## Telemetry & Preview
- **Preview URL:** <Firebase pr-N link>
- **Run cost & tokens:** $<cost> (Flash-Lite / Flash / Pro breakdown) · Month-to-date: $<mtd> / $<cap>
```

---

## 4. GCS State Buckets, Spend Caps & Chatbot Flag Alerts

### Research Agent Bucket (`gs://<project>-source-cache/`)
| Prefix | Retention | Purpose |
| :--- | :--- | :--- |
| `ledger/<YYYY-MM>.json` | Permanent | Atomic generation-matched spend log (`MONTHLY_CAP_USD = 15`, `MAX_BUDGET_USD = 4`). Hard-blocks job start if `mtd + run_cap > monthly_cap`. |
| `cache/` | **90 days** | Normalized `.txt` extractions + FTS5/DuckDB indexes reused across sequential Cloud Run executions. |
| `manual/` | 90 days | Browser-uploaded official PDFs for CAPTCHA-protected sites (`sourcetext.py` checks here before skipping). |
| `runs/` | 7 days | Structured JSONL run transcripts. |

### Advocacy Chatbot Bucket (`gs://<project>-chat-state/`)
| Prefix | Retention | Purpose |
| :--- | :--- | :--- |
| `ledger/<YYYY-MM>.json` | Permanent | Two-bucket monthly cap (`$10/mo` core Vertex chat + `$4/mo` / `300` external Europe PMC counterargument checks). Gracefully degrades to `$0` FTS5 retrieval mode if exhausted. |
| `flags/<YYYY-MM-DD>.json` | 90 days | SHA-256 deduplicated log of credible visitor counterarguments/gaps (`good_point_flagged` logs capped at `5` alert notifications per day). |
