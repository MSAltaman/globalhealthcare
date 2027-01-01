# Frontend & Visual Documentation Architecture (`site/`)

**Goal:** Deliver a cohesive user experience across the interactive Atlas ([site/index.html](../../site/index.html)), the standalone UCA — Universal Care for All whitepaper ([site/plan.html](../../site/plan.html)), and the live Architecture walkthrough ([site/architecture.html](../../site/architecture.html)), aligned with the visual system of `johnbojanski.com`.

---

## 1. Unified Shell & Design System

All three top-level entrypoints (`index.html`, `plan.html`, `architecture.html`) share the same dark-navy JB `.site-header` (`#071426`), `JB` monogram identity, responsive mobile menu drawer (`<= 980px`), `favicon.svg` monogram icon, and consistent navigation links:

- **The ideal system** (`#blueprint`) · **US today** (`#ranking`) · **US options** (`#research` / `#plan` sub-tabs) · **UCA Plan** (`plan.html`) · **Evidence** (`#financing`..`#outcomes`) · **Countries** (`#countries`) · **How we know** (`#about`) · **Architecture** (`architecture.html`) · **Ask the Atlas** (chat drawer trigger when configured) · **`johnbojanski.com ↗`**.

| Token / Role | Hex / Value | Usage |
| :--- | :--- | :--- |
| Header & Hero Surface | `#071426` (`--navy`) | Unified top navigation bar, page hero banners, and print hero on `plan.html` |
| Architecture Stage Palette | `#f8fbff` / `#f0f6fb` | Cool sky/pale-blue interactive pipeline canvas (`site/architecture.html`) |
| Automated Flow Accents | `#1265db`, `#247de3`, `#087fa4` | Cobalt/cyan highlights for indexing, drafting, CI/BigQuery, and CodeRabbit gates |
| Human Accountability Gate | `#ae750a` (ink), `#fff4de` (fill), `#d2a84a` (border) | Human PR approval, `"Veer Check"` pauses, and monthly cap stops |
| Live Status Marker | `#166534` / `#dcfce7` (`LIVE IN PRODUCTION`) | Production status chip on `site/architecture.html` |

---

## 2. Live Entrypoints (`site/`)

### A. Interactive Atlas (`site/index.html`)
- **Hash-routed SPA:** 13-part Ideal System blueprint, Country Ranking (with sort & weight sensitivity), Track B Research (`Ten questions, in order`), UCA (`#plan`) summary, 10 Comparative Evidence tabs (including Drug & Procedure Prices), Interactive World & Cost-Growth Maps (`Leaflet` + `assets/world.js`), 55 country modal profiles, and Sources/Method audit.
- **Ask the Atlas Chat Drawer (`#chat-drawer`):** Solves stateless SHA-256 PoW challenges against Cloud Run `atlas-chat`, formats **bold** / bulleted Grok-style conversational responses via XSS-escaped markdown rendering (`formatChatHtml`), shows clickable verified Atlas doc chips and separate external Europe PMC links, and highlights flagged visitor counterarguments.

### B. UCA — Universal Care for All Whitepaper (`site/plan.html` → `/plan`)
- Standalone policy report compiling verified US/peer data: 55-country myth audit, collapsible **ACA Subsidy Expiration Impact Statement**, 11-country OECD wage & OOP table, `$5.3T` fiscal ledger, 6 pillars (`120%–140%` Medicare hospital floor, job-portable pool, PBM/vertical separation), **3-Way Comparison** (`Atlas` vs. `Bernie Sanders S. 1506` vs. `Mark Cuban 10Plan / Cost Plus Wellness` + `H.R. 11321`), 4-stakeholder pros/cons, 6-year rollout, and auto-expanding **Print / Save Full PDF** support.

### C. Architecture Walkthrough (`site/architecture.html`)
1. **Header, Live Chips & 4 Subsystem Cards:** Real counts (`55` countries, `5,707` verified claims, `15` topics, `14` reports, `1,790` indicators), scheduled cron cadences, `/plan` + `/legislation` delivery, CodeRabbit PR governance, and Cloud Run advocacy AI.
2. **9-Node Isometric SVG Pipeline + 7-Chapter Playback & 7 Scenarios:** Covers weekly Vertex Gemini runs, Ask the Atlas chatbot debate + Europe PMC check, compiled `/plan` & BigQuery delivery, HTTP `403` Playwright fallback, Monday `$0` stats refresh, no-op exits, and GCS spend-cap stops—highlighting **CodeRabbit PR Review, Security + $15 Cap** directly inline before Human Approval.
3. **Expandable Reference Accordions:** Exact file lineage, chatbot FTS5/guardrail specs, CodeRabbit scanner inventory, GitHub Actions workflows, and internal design docs.
