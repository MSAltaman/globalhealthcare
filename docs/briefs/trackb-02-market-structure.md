# Track B 02 brief: market structure and the rules any reform needs

Written 9 December 2026. Queue item `trackb-02` in `config/topics.json`; topic id `market-structure`. The run follows "Investigation runs" in CLAUDE.md. Read `docs/research/trackb-01-zero-cost-sharing-feasibility.md` first: this investigation tests one of its assumptions.

## The question

**What ownership and conduct rules must exist for any US reform (single payer, a public option, all-payer price regulation, or changes within today's system) to deliver its savings, given that the largest insurers also own pharmacy benefit managers, pharmacies, physician practices and data businesses?**

## Why this question, and why now

Track B 01 found that care with no charges at the point of use could fit within today's spending, but only with all-payer price regulation, one billing standard and drug negotiation for every payer. It assumed the savings stay in the system. That assumption is weak if the same company sets prices on one side and collects them on the other.

The argument that prompted this brief (Mark Cuban, on X, December 2026) is that removing the insurance business, or moving to Medicare for All, would leave vertically integrated companies profiting through their non-insurance businesses, unless those businesses are divested first. Initial checks, to be re-verified in this run:

- UnitedHealth Group's 2025 outlook put Optum's operating earnings at $12.55-12.85 billion against UnitedHealthcare's $9.0-9.3 billion (Business Wire, 29 July 2025).
- UnitedHealthcare paid Optum physician practices about 17% more than non-Optum practices in the same region (Health Affairs 2025; Brown University and UC Berkeley).
- After UnitedHealth acquired physician practices, Medicare Advantage payments tied to them rose by about $250 million a year through more recorded diagnoses (Brown University, April 2026).
- Prices rose about 11% at surgery centers after Optum bought them, concentrated where Optum had more market share (Health Affairs, February 2026).
- The FTC found the three largest PBMs are vertically integrated with the largest insurers and marked up specialty generic drugs by $7.3 billion over 2017-2022 (FTC interim staff reports, July 2024 and January 2025).

The other side, which must get equal care:
- A Health Affairs study (2026) found insurers' acquisitions of surgery centers were not associated with changes in performance, and noted little evidence on vertical integration's impacts.
- There is a published economic case for integration: coordinated care, value-based payment and lower transaction costs (for example Orszag and Rekhi, NEJM Catalyst, 2020).
- Two of Cuban's statements need checking before the atlas repeats them: that integrated conglomerates "control 20% of GDP" (US health spending is about 18% of GDP in total, CMS 2024) and that no peer country faces comparable conglomerates.

## Sub-questions, in priority order

1. **Mechanisms.** Through which channels can a vertically integrated company recapture savings from a reform? For each, what is measured (not alleged)?
   - Related-party payments and the medical loss ratio (payments to owned providers count as medical spending).
   - Self-referral and steering to owned providers, pharmacies and surgery centers.
   - Risk-adjustment coding (upcoding) in Medicare Advantage and any program that pays by risk score.
   - PBM spread pricing, rebate retention, affiliated specialty-pharmacy markups.
   - Foreclosure of rivals (contract terms, network exclusion, data advantages).
2. **Size.** How large is each channel today, in dollars or percent, from measured sources? Which share of the largest companies' earnings comes from non-insurance businesses (UnitedHealth, CVS Health and Aetna, Cigna and Express Scripts, Elevance and Carelon)? Use company filings (10-K segment tables), not press coverage.
3. **Options and their evidence.** For each, what has been tried, where, and what happened?
   - **Structural separation:** forced divestiture of PBMs, pharmacies or provider groups from insurers (proposals in Congress and states; Arkansas's 2025 law barring PBM owners from owning pharmacies and its court history).
   - **Conduct rules:** related-party payments counted at independent-provider rates for the medical loss ratio; site-neutral payment; all-payer rate setting (Maryland); bans on self-preferencing; transparency and audit rights.
   - **PBM reform:** pass-through pricing, delinking PBM pay from drug list prices, rebate pass-through (federal and state laws, employer contracts).
   - **Risk-adjustment reform:** coding-intensity adjustments, audits (CMS RADV), excluding diagnoses from chart reviews.
   - **Antitrust enforcement:** merger review of vertical deals, the FTC PBM case, DOJ actions.
4. **Peer countries.** How do the Netherlands, Switzerland and Germany (private or quasi-private insurers) govern insurer ownership of providers and pharmacies, insurer profits, and pricing? Is the "no comparable conglomerates" claim true? Use the atlas's country profiles and the European Observatory reviews.
5. **Fit with Track B 01.** Which options are prerequisites for all-payer price regulation to deliver its savings, which are complements, and which are unnecessary under each reform path?

## Four lenses (required section of the report)

- **Patients:** prices, premiums, access, choice of provider and pharmacy.
- **Doctors and health workers:** employment, pay, clinical autonomy, referral pressure.
- **Companies:** what integrated firms lose and gain; what independent practices, pharmacies and rival insurers gain; investment and innovation effects; legal and transition costs.
- **Countries and taxpayers:** Medicare Advantage and Part D spending, enforcement cost, effect on savings from other reforms.

## Sources to prefer

1. Government: FTC PBM reports and case filings; MedPAC reports (Medicare Advantage coding, vertical integration); CMS data and rules; HHS Office of Inspector General audits; GAO; CBO; state laws and court rulings.
2. Peer-reviewed: Health Affairs, JAMA, NEJM, Health Services Research, Journal of Health Economics studies of vertical integration, MA coding, PBM pricing.
3. Company filings: 10-K segment results for UnitedHealth, CVS Health, Cigna, Elevance (earnings by segment).
4. Established research: KFF, Commonwealth Fund, Brookings, AEI, RAND, Petris Center (UC Berkeley), with stance noted. Advocacy and industry sources (PCMA, AHIP, think tanks of any leaning) only as labelled positions, never as sole support for a fact.
5. Peer countries: European Observatory Health Systems in Transition reviews; national competition authorities (Netherlands ACM, Swiss COMCO, German Bundeskartellamt).

## Limits for one run

- At most 12 new sources and 25 claims per run (USA section up to 20, cross-country up to 10, peer-country sections up to 5 each). The investigation may span two or three runs on the same branch.
- Every fact in the report cites an anchored, verified claim. Atlas arithmetic (sums, shares) is labelled and cites the claims it uses.
- Measured results, projections and allegations (lawsuits, complaints, advocacy) are labelled as such.

## Deliverable

`docs/research/trackb-02-market-structure.md`, structured as:

1. Short answer.
2. How vertical integration works in US health care today (with segment earnings).
3. The mechanisms, each with its measured size and evidence quality.
4. The options compared (table: mechanism addressed, evidence of effect, where tried, risks and costs).
5. Peer countries.
6. The four lenses.
7. What this changes about Track B 01 and the proposed system.
8. Evidence gaps.
9. The next most consequential question (confirm or revise Track B 03, the all-payer price level).

Plus the evidence file `data/topics/market-structure.json` with every anchored claim the report cites.
