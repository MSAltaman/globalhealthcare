# Track B 04 brief: US drug prices and how to bring them to peer levels

Written 10 December 2026. Queue item `trackb-04` in `config/topics.json`; topic id `drug-prices`. The run follows "Investigation runs" in CLAUDE.md. Read first: `docs/research/trackb-01-zero-cost-sharing-feasibility.md` (which named drug prices as one of the two large price gaps), `docs/research/trackb-02-market-structure.md` (pharmacy benefit managers, vertical integration and pharmacy steering) and `docs/research/trackb-03-price-level.md` (which recommended this question next).

## The question

**How far above peer countries are US prescription drug prices, after rebates and discounts, and which ways of setting or negotiating prices would close the gap without cutting access to medicines or the supply of new ones?**

## Why this question

Track B 01 found that zero cost at the point of care is affordable only if prices fall toward peer levels, and drugs are the second large gap after hospital and physician prices (Track B 03). Every peer country in the atlas negotiates or sets drug prices centrally. The US began Medicare negotiation under the Inflation Reduction Act in 2026. The main counter-argument, that lower prices mean fewer new medicines, needs the same careful treatment as the price gap itself.

## Sub-questions, in priority order

1. **The price gap.** US prices compared with peer countries, for brand-name and generic drugs separately, before and after rebates (RAND international price comparisons, ASPE, OECD, GAO). State what each comparison measures (list price, net price, volume weights, which countries).
2. **Who keeps the money.** How list prices, rebates and fees split between manufacturers, PBMs, insurers, wholesalers and pharmacies (FTC PBM reports, peer-reviewed studies). Build on Track B 02's PBM findings; do not redo them.
3. **US tools tested so far.**
   - Medicare drug price negotiation under the IRA: the first negotiated prices (effective 2026), the 2027 list, measured or CBO-projected savings.
   - The IRA inflation rebates and the Part D redesign ($2,000 out-of-pocket cap).
   - The VA and Medicaid best-price and rebate systems: prices achieved and access effects (VA formulary limits).
   - State actions: prescription drug affordability boards (Colorado, Maryland, others), importation programmes (Florida).
4. **Peer-country methods and results.** Germany (AMNOG benefit assessment), France (HAS/CEPS), the UK (NICE thresholds and the VPAG rebate scheme), Japan (biennial price cuts), Australia (PBAC), Canada (PMPRB), and international reference pricing. What each pays, how fast new drugs become available (launch delays, share of new medicines covered), and shortages.
5. **Innovation.** Evidence on how lower prices or revenue affect R&D and new drug approvals: CBO's estimate for the IRA, peer-reviewed studies of revenue elasticity of innovation, the US share of global pharmaceutical revenue and R&D. Report industry and advocacy estimates as labelled positions.
6. **Savings at each level.** Using cited evidence, what US spending would be at peer-average net prices, or at a set multiple of them. Atlas arithmetic, labelled, citing every input claim.

## Four lenses (required section)

- **Patients:** out-of-pocket costs, adherence (skipping doses for cost), access to new medicines, shortages.
- **Doctors and health workers:** prescribing freedom, prior authorisation and formulary burden.
- **Companies:** manufacturers (brand, generic, biotech start-ups), PBMs, insurers, pharmacies, employers.
- **Countries and taxpayers:** Medicare and Medicaid spending, federal budget, the US role in funding global R&D.

## Sources to prefer

1. Government: ASPE, CMS (negotiation programme files), CBO, GAO, FTC, VA, state drug affordability boards.
2. Peer-reviewed: JAMA, Health Affairs, NEJM, Journal of Health Economics, Value in Health, BMJ.
3. Established research: RAND, KFF, Commonwealth Fund, IQVIA (state its industry clients), USC Schaeffer Center (state its funding); PhRMA, AARP and similar only as labelled positions.
4. Peer countries: OECD (including its pharmaceutical reports), European Observatory, NICE, G-BA/IQWiG, PBAC, PMPRB annual reports; EFPIA W.A.I.T. indicator (industry, labelled) for launch delays.

## Limits for one run

- At most 12 new sources and 25 claims per run (USA up to 20, cross-country up to 10, peer countries up to 5 each). Expect two or three runs on the same branch.
- Every fact in the report cites an anchored, verified claim. Atlas arithmetic is labelled and cites its inputs.
- Measured results, projections and positions are labelled as such.

## Deliverable

`docs/research/trackb-04-drug-prices.md`, structured as:

1. Short answer: the size of the gap, which tools close it, and the trade-offs the evidence shows.
2. The price gap, by drug type and price measure.
3. Who keeps the money between list and net price.
4. US tools tested so far, and their results.
5. Peer-country methods: prices, access to new medicines, shortages.
6. Innovation: what the evidence and the projections say.
7. Savings at peer price levels (atlas arithmetic).
8. The four lenses.
9. What this changes about Tracks B 01 to 03 and the proposed system.
10. Evidence gaps.
11. The next most consequential question (confirm or revise Track B 05, financing).

Plus the evidence file `data/topics/drug-prices.json`.
