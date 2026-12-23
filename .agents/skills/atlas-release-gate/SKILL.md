---
name: atlas-release-gate
description: >-
  Run end-to-end Global Healthcare Atlas pre-merge validation, CodeRabbit review
  checks, CI tracking, squash merge, and cache-busted staging browser verification.
  Use when preparing or landing PRs across data/, docs/research/, chatbot/, or site/.
---

# Atlas Release Gate

Execute every verification step cleanly before merging changes to `main` or
recommending production approval.

## Steps

1. Run full local integrity checks in the workspace virtualenv:
   - `python scripts/build_site_data.py`
   - `python scripts/validate.py`
   - `python scripts/verify_claims.py --check`
   - `python -m pytest -q tests --ignore=tests/browser`
2. Scan staged HTML/JS/Markdown changes to confirm zero internal GCP project IDs,
   `gs://` bucket URIs, service account emails, `.a.run.app` endpoints, or raw
   chatbot firewall thresholds appear in public `site/` or `docs/` files.
3. Push the feature branch, confirm `Check data and deploy site` (including
   Chromium Playwright smoke tests) and CodeRabbit PR checks pass with zero
   unresolved critical findings.
4. Squash-merge to `main`, wait for the `staging` deploy job on `main` to finish,
   and visually inspect the target staging route with a `?v=<short_sha>`
   query parameter (bypassing the 5-minute `Cache-Control` edge TTL) before
   reporting ready for production approval.
