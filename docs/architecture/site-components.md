# Frontend & Visual Documentation Architecture (`site/` & `johnbojanski.com`)

**Goal:** Align the Global Healthcare Atlas UI and its workflow documentation with the visual, progressive-disclosure standard of `johnbojanski.com/documentation/reporting-workflow/`.

---

## 1. Visual Design System

Shared palette and interaction grammar across `site/architecture.html` and the modularized `site/` application:

| Token / Role | Hex / Value | Usage |
| :--- | :--- | :--- |
| Canvas & Lower Band | `#f8fbff` / `#f0f6fb` | Airy ice-white top walkthrough stage; cool pale-blue technical deep-dive band |
| Primary Ink & Headings | `#102c4d` / `#183d65` | High-contrast navy typography (`Inter` / system sans + `ui-monospace` tabular figures) |
| Automated Flow Accents | `#1265db`, `#247de3`, `#087fa4` | Cobalt/cyan highlights for automated collection, indexing, drafting, CI, and staging |
| Human Accountability Gate | `#ae750a` (ink), `#fff4de` (fill), `#d2a84a` (border) | Reserved strictly for human PR review, *"Veer Check"* pauses, and budget-cap refusals |
| Honesty & Scope Markers | `ILLUSTRATED WORKFLOW · NOT LIVE` | Explicit boundary labels on interactive walkthroughs and *"atlas arithmetic"* tags |

---

## 2. Architecture Walkthrough Page (`site/architecture.html` → `/architecture`)

Modeled on `johnbojanski.com/documentation/reporting-workflow/`:
1. **Header & Allowance Strip:** Title, lede (*"One pre-indexed pipeline, parallel Vertex workers, one cold review wall. You make the final call."*), cadence summary, and `$15/mo` cap badge.
2. **Illustrated Landscape + 8 Interactive Hotspots:** Bespoke isometric landscape (`site/assets/architecture-landscape.png`) with overlaid circular hotspots, animated data packets, and cool-blue-to-amber transition at `Human review → Production`.
3. **7-Stage Playback Bar + 5 Scenarios:**
   - Stages: `Harvest` → `Draft` → `Gate` → `Verify` → `Stage` → `Review` → `Publish`
   - Scenarios: *Topic or country run*, *Track B "Veer Check" pause*, *403 fallback & manual drop*, *Budget cap reached ($15/mo)*, and *Weekly $0 indicator refresh*.
4. **"Behind the Flow" Technical Accordions:** Mechanism pills + collapsed `<details>` reference grids detailing GCP Terraform modules, SHA-256 anchoring, cold-wall isolation, and Vertex AI model boundaries.

---

## 3. Planned Modularization of `site/index.html` (Phase 3)

`site/index.html` is currently 2,197 lines in a single file. Refactor into clean ES modules under `site/js/` (zero backend runtime; preserves `data/bundle.js` for `file://` and Playwright `tests/browser/test_smoke.py`):
- `site/js/router.js` — Hash routing, `STORY` navigation, and modal window (`#profile-window`).
- `site/js/charts.js` — Maps (`world.js` + Leaflet), bar charts, and financing stacked bars.
- `site/js/blueprint.js` — **13-Part Ideal System Blueprint** view (unlocked once ≥4 `PARTS` are scored; links each part to benchmark peer countries, US gap, and Track B report).
- `site/js/equity-simulator.js` — **Interactive 4-Stakeholder US Transition Model** (*Patients, Doctors & Health Workers, Companies, Countries & Taxpayers*). Every baseline number, lever bound, and *"atlas arithmetic"* formula binds directly to verified Track B claims and `data/indicators/`.
- `site/js/evidence.js` — Clickable `[[claim_id]]` citation drawer showing source tier, funding note, exact `locator`, and dual-verification status.
