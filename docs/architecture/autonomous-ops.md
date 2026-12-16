# Autonomous Cloud Operations & Cost Governance

**Goal:** 100% Mac-free execution in GitHub Actions and Google Cloud Run, while preserving complete human strategic visibility and keeping ongoing maintenance within `~$5–$10/month`.

---

## 1. Execution Model: Mac-Free, Not Blind

Autonomous runs never require a local laptop to stay online, yet never auto-chain major policy decisions without review:

1. **Scheduled & On-Demand Triggers:**
   - **Weekly `$0` Data Cron (`.github/workflows/`):** Runs `fetch_indicators.py --stats-only`, `score.py`, `validate.py`, and `verify_claims.py --check`. Opens a PR automatically only if official WB/WHO/OECD/Eurostat values changed.
   - **Cloud Run Job (`research-agent`, `2 vCPU / 4 GiB`):** Triggered by Cloud Scheduler or manually from any browser/phone via `.github/workflows/agent.yml` (`workflow_dispatch`).
2. **Track B "Brief-then-Run" Gate:**
   - Track B investigations `#7` (*Workforce & capacity*), `#8` (*Dental & long-term care*), and `#9` (*Legal, political & transition path*) are **never auto-chained** in one unattended sweep.
   - When Cloud Run completes one item, it opens a PR and pauses. The queue will not advance to the next dependent Track B investigation until the PR is reviewed and merged (allowing you to adjust the next brief in `docs/briefs/` if findings shift direction).

---

## 2. Standardized PR "Veer Check" Digest

Every autonomous Cloud Run PR begins with a structured digest generated from run telemetry and verified outputs:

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

## 3. GCS Cache, Ledger & Admission Controls

Bucket: `gs://<project>-source-cache/`

| Prefix | Retention | Purpose |
| :--- | :--- | :--- |
| `ledger/<YYYY-MM>.json` | Permanent | Atomic generation-matched spend log (`MONTHLY_CAP_USD = 15` post-launch; `40` during buildout). Hard-blocks job start if `mtd + run_cap > monthly_cap`. |
| `cache/` | **90 days** *(upgraded from 7d)* | Normalized `.txt` extractions + FTS5/DuckDB indexes reused across sequential Cloud Run executions. |
| `manual/` | 90 days | Browser-uploaded official PDFs for CAPTCHA-protected sites (`sourcetext.py` checks here before skipping). |
| `runs/` | 7 days | Full structured JSONL run transcripts for auditability. |

---

## 4. Cold-Reviewer Cutover Protocol

Before switching cold support verification (`verification.supports`) from `Opus 5.5` to `Gemini Pro` in unattended Cloud Run jobs:
1. Run an offline benchmark against a stratified sample of existing claims in `data/countries/` and `data/topics/` (including historically failed claims from git history).
2. Require high agreement on `fail` detection (scope, date, overstatement, causation, out-of-passage details).
3. Only update `agent/run.py` default reviewer after benchmark sign-off via PR.

---

## 5. BigQuery Extension Plan

Extend `scripts/load_bigquery.py` to load Track B and topic data alongside country profiles:
- `topic_claims`: one row per topic/investigation claim (`topic_id`, `section`, `valence`, `data_year`, `verification`, `raw` JSON).
- `topic_sources`: shared sources per topic (`funding_note`, `tier`, `url`, citation counts).
- Views in `bigquery/views/`: add `70_trackb_stakeholder_summary.sql` joining verified Track B claims with `us_vs_countries` indicator baselines.
