---
name: atlas-release-gate
description: >-
  Serve Global Healthcare Atlas changes locally first for user visual preview
  and explicit approval before creating PRs, pushing branches, or merging to
  main/staging/production. Use when iterating on site/, chatbot/, or UI changes.
---

# Atlas Local-First Review & Release Gate

Always generate and verify UI, architecture, and content changes **locally
first** so the user can view and approve them without waiting on PR/CI queues.

## Steps

1. Run local build & integrity checks in the workspace virtualenv:
   - `python scripts/build_site_data.py`
   - `python scripts/validate.py`
   - `python scripts/verify_claims.py --check`
   - `python -m pytest -q tests --ignore=tests/browser`
2. Scan modified public HTML/JS/Markdown files to confirm zero internal GCP
   project IDs, `gs://` bucket URIs, service account emails, `.a.run.app`
   endpoints, or raw chatbot firewall thresholds are present.
3. Serve `site/` locally (`http://127.0.0.1:<port>/...`) and provide both the
   local HTTP preview URL and `file://` path so the user can inspect and
   approve the exact output before pushing or opening an isolated PR.
4. Only after explicit user approval, push to a branch, confirm `Check data and
   deploy site` (Playwright smoke tests) and CodeRabbit pass, and follow
   requested staging/production promotion steps.
