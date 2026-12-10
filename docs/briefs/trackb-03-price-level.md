# Track B 03 brief: the all-payer price level that keeps providers viable

Written 10 December 2026. Queue item `trackb-03` in `config/topics.json`; topic id `price-level`. The run follows "Investigation runs" in CLAUDE.md. Read first: `docs/research/trackb-01-zero-cost-sharing-feasibility.md` (which recommended this question) and `docs/research/trackb-02-market-structure.md` (which found that related-party pricing and coding rules are prerequisites for any price regulation to hold).

## The question

**At what all-payer payment level, set as a percentage of Medicare, do US hospitals and physician practices stay financially viable, and how much spending does that free up compared with today's commercial prices?**

## Why this question

Track B 01 found that zero cost at the point of care fits within today's spending only with all-payer price regulation, and that the level cannot be plain Medicare rates: commercial plans pay hospitals about 254% of Medicare, while Medicare pays the average hospital about 12% less than its costs (MedPAC, March 2026), and "relatively efficient" hospitals come close to breaking even on Medicare. The level chosen decides three of Track B's four targets at once: clinicians not paid less, providers viable, and the cost to taxpayers and employers.

## Sub-questions, in priority order

1. **Costs and margins.** What do MedPAC and CMS cost reports show for Medicare and all-payer margins by hospital type (efficient, safety-net, rural, critical access, teaching, for-profit and non-profit)? How much of the gap between commercial and Medicare prices reflects cost differences versus market power?
2. **Tested price levels.** What happened where payment was capped or set for all payers?
   - Maryland's all-payer rate setting and global budgets (since 1977; Total Cost of Care Model since 2019).
   - Montana's state employee plan reference pricing (about 234% of Medicare) and its hospital finances.
   - Oregon's state employee hospital payment cap (200% of Medicare in network, since 2019).
   - North Carolina's state health plan attempt and other state caps or public options (Colorado, Washington, Indiana's price legislation).
   - RAND and others' evidence on hospital finances after price limits.
3. **Cost response.** When prices fall, do hospitals cut costs, cut services, close, or shift costs to other payers? Evidence on "cost shifting" (for and against), hospital cost growth under budget pressure, and closures (rural hospitals especially).
4. **Physician practices.** Physician payment as a share of Medicare (commercial roughly 120-140% of Medicare in many studies), the Medicare physician fee schedule's adequacy, and how a single level would affect practice income, consistent with Track B's target that clinician pay does not fall.
5. **Savings at each level.** Using the cited evidence, what would 120%, 150%, 175% and 200% of Medicare for hospitals mean for commercial spending, and which hospitals would lose money at each? Atlas arithmetic, labelled, citing every input claim.
6. **Peer countries.** How Germany (DRG prices), France, the Netherlands and Switzerland set hospital prices for all payers, and what happened to hospital finances and supply.

## Four lenses (required section)

- **Patients:** premiums, access, local hospital availability (rural closures), waits.
- **Doctors and health workers:** pay, employment, staffing levels.
- **Companies:** hospitals and systems (for-profit and non-profit), insurers, employers (premium savings, wage pass-through), device and drug makers.
- **Countries and taxpayers:** federal and state spending, safety-net support needs.

## Sources to prefer

1. Government: MedPAC reports and data book, CMS cost reports and rules, Maryland Health Services Cost Review Commission, state employee plan reports (Montana, Oregon, North Carolina), GAO, CBO, state legislative fiscal notes.
2. Peer-reviewed: Health Affairs, JAMA, NEJM, Journal of Health Economics studies of hospital prices, cost shifting and closures.
3. Established research: RAND hospital price studies, Urban Institute, KFF, Commonwealth Fund, Brookings, AEI, Petris Center; industry positions (American Hospital Association) only as labelled positions.
4. Peer countries: European Observatory reviews, OECD.

## Limits for one run

- At most 12 new sources and 25 claims per run (USA up to 20, cross-country up to 10, peer countries up to 5 each). Expect two or three runs on the same branch.
- Every fact in the report cites an anchored, verified claim. Atlas arithmetic is labelled and cites its inputs.
- Measured results, projections and positions are labelled as such.

## Deliverable

`docs/research/trackb-03-price-level.md`, structured as:

1. Short answer: the range of viable levels the evidence supports, and its uncertainty.
2. What hospitals and practices cost and earn today, by type.
3. Where prices have been capped or set for all payers, and what happened.
4. How providers respond to lower prices.
5. Savings and losers at 120-200% of Medicare (atlas arithmetic).
6. Peer countries.
7. The four lenses.
8. What this changes about Tracks B 01 and 02 and the proposed system.
9. Evidence gaps.
10. The next most consequential question (confirm or revise Track B 04, drug prices).

Plus the evidence file `data/topics/price-level.json`.
