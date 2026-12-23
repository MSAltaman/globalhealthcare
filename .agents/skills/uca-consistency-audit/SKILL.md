---
name: uca-consistency-audit
description: >-
  Audit numeric and policy consistency across data/, docs/research/us-concrete-plan.md,
  site/plan.html, site/index.html, site/architecture.html, and chatbot/build_index.py.
  Use after updating UCA policy figures, legislation impacts, or country/claim counts.
---

# UCA & Corpus Consistency Audit

Keep policy benchmarks, ledger totals, and compiled site telemetry aligned
across every user-facing surface and chatbot index.

## Steps

1. Rebuild site telemetry (`python scripts/build_site_data.py`) and inspect
   `site/data/telemetry.json` for live verified counts (`countries`,
   `claims_verified`, `topics`, `reports`, `indicators`).
2. Compare `chatbot/build_index.py` counts against `site/data/telemetry.json`
   when `chatbot/atlas_chat.db` or prompt fixtures are updated, ensuring chat
   smoke tests reflect current verified totals.
3. Cross-check `UCA — Universal Care for All` assumptions (decoupled employment,
   total national health spend baseline, ACA impact metrics, and comparison rows
   against Cuban 10Plan and S. 1506) across `docs/research/us-concrete-plan.md`,
   `site/plan.html`, and `site/index.html`.
4. Confirm `scripts/validate.py` and `scripts/verify_claims.py --check` exit 0
   with zero failed or unanchored claims.
