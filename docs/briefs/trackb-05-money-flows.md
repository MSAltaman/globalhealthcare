# Track B 05 brief: where the US health dollar goes, and who keeps it

Written 11 December 2026. Queue item `trackb-05` in `config/topics.json`; topic id `money-flows`. The run follows "Investigation runs" in CLAUDE.md. Read first:
- `docs/research/trackb-02-market-structure.md`: insurer, PBM and provider ownership, related-party payments, coding.
- `docs/research/trackb-03-price-level.md`: hospital and physician prices, provider viability.
- `docs/research/trackb-04-drug-prices.md`: who keeps the money between list and net drug prices.
- The site's "Where the money goes" page, from the OECD health accounts in `data/indicators/<ISO3>.json` (`spending_by_provider`, `spending_by_function`). It shows which kind of provider receives the money. It does not show who owns the provider or what it keeps as profit, and that is this investigation's job.

Start where those reports stopped. Do not redo their findings, and never restate an indicator value as a claim.

## The question

**Of each dollar the US spends on health care, how much goes to care, to administration and to profit, which companies and sectors keep it, and how do integrated companies move money between the businesses they own?**

## Why this question

The OECD accounts show that the US spends about twice its peers per person. The largest gaps are in doctors' practices, hospitals, pharmacies, outpatient care and administration. They cannot say how much of that is higher prices paid to clinicians, how much is overhead, and how much is profit. They also cannot say where an integrated company books it: the largest insurers now own physician practices, pharmacies and PBMs, so a payment counted as care can return to the insurer's parent. Track B 02 found that conduct rules are a prerequisite for any reform. This investigation measures the money those rules would govern, so that the policy plan can target the largest flows first.

## Sub-questions, in priority order

1. **The US dollar, by service and by type of cost.** CMS National Health Expenditure Accounts: spending by service (hospital, physician and clinical, prescription drugs, nursing homes, home health) and the "net cost of health insurance" (administration plus insurer profit). Peer-reviewed estimates of billing- and insurance-related administrative costs, on the payer side and the provider side. State what each estimate counts.
2. **Margins by sector.** Measured profit margins, with the source's definition and year, for:
   - hospitals: non-profit, for-profit and public; MedPAC, peer-reviewed studies; Kaufman Hall or AHA only as labelled industry sources;
   - physician practices: owner income, and practices owned by hospitals, insurers or private equity;
   - health insurers: underwriting margin, medical loss ratio, by market (employer, Medicare Advantage, Medicaid managed care); NAIC and 10-K filings;
   - PBMs: spread pricing, rebate retention and fees (FTC reports; the PBM items Track B 04 could not cover belong here);
   - pharmacies and wholesalers; drug and device manufacturers (GAO or peer-reviewed profitability comparisons).
3. **How integrated companies move money.** For UnitedHealth (Optum), CVS Health (Aetna, Caremark, Oak Street), Cigna (Evernorth, Express Scripts) and Elevance (Carelon):
   - revenue and operating earnings by segment, and intersegment eliminations, from 10-K filings;
   - what is known about related-party prices, for example payments from an insurer to its own practices or PBM, and how they count toward the medical loss ratio (FTC, GAO, HHS OIG, state regulators).

   Build on Track B 02's claims; don't repeat them.
4. **Private equity and other owners.** Measured effects of private-equity or insurer ownership of practices, hospitals and nursing homes on prices, spending and quality (peer-reviewed studies; FTC or DOJ actions as findings, lawsuits as allegations).
5. **Where profit goes.** The share of large health companies' earnings returned to shareholders through buybacks and dividends (10-K cash-flow statements), and the value of non-profit hospitals' tax exemptions against their charity care (peer-reviewed studies, IRS Schedule H analyses, CBO or GAO).
6. **Peer countries.** How Germany, the Netherlands, Switzerland and France limit profit or overhead:
   - not-for-profit basic insurance and sickness funds; administrative cost caps;
   - rules on insurer and provider ownership;
   - regulated pharmacy and wholesaler margins;
   - hospital ownership mix and margins.

   European Observatory reviews and national regulators.
7. **The gap, decomposed.** Using cited evidence only, what share of the US-peer spending gap the evidence attributes to prices, administration and volume of care, and how much of the US dollar ends as profit. Atlas arithmetic, labelled, citing every input claim, with each study's year and scope stated.

## Four lenses (required section)

- **Patients:** what higher margins and overhead cost them in premiums, deductibles and prices; steering to owned providers or pharmacies.
- **Doctors and health workers:** the share of practice revenue that reaches clinicians; employment by insurers, hospitals and private equity; administrative burden.
- **Companies:** insurers, PBMs, hospital systems, independent practices, pharmacies, employers paying premiums; what conduct or profit rules would mean for each.
- **Countries and taxpayers:** Medicare Advantage and Medicaid managed-care payments that become profit; tax exemptions; what peer-style limits could save.

## Sources to prefer

1. Government: CMS (NHE accounts, MLR filings), MedPAC, MACPAC, GAO, CBO, FTC, HHS OIG, state insurance regulators, IRS; SEC 10-K filings for company figures (never press coverage).
2. Peer-reviewed: Health Affairs, JAMA, NEJM, Annals of Internal Medicine, Journal of Health Economics, Milbank Quarterly.
3. Established research: KFF, Commonwealth Fund, RAND, Brookings, AEI, Petris Center, Urban Institute (stance noted). Industry sources (AHA, AHIP, PCMA, Kaufman Hall) and advocacy only as labelled positions.
4. Peer countries: European Observatory Health Systems in Transition reviews, OECD, national competition and insurance regulators (e.g. NZa, FINMA, BAS).

## Limits for one run

- At most 12 new sources and 25 claims per run (USA up to 20, cross-country up to 10, peer countries up to 5 each). Expect two or three runs on the same branch.
- Every fact in the report cites an anchored, verified claim. Atlas arithmetic is labelled and cites its inputs.
- Company figures come from 10-K filings. Margins always carry their definition (operating, net, underwriting) and year.
- Measured results, projections, allegations and positions are labelled as such.

## Deliverable

`docs/research/trackb-05-money-flows.md`, structured as:

1. Short answer: how the US dollar divides between care, administration and profit, and where the largest flows are.
2. The US dollar by service and type of cost (NHE, administrative cost studies).
3. Margins by sector, with definitions.
4. How integrated companies move money: segments, intercompany payments, related-party rules.
5. Private equity and other owners.
6. Where profit goes: shareholder returns and tax exemptions.
7. How peer countries limit profit and overhead.
8. The US-peer gap, decomposed (atlas arithmetic).
9. The four lenses.
10. What this changes about Tracks B 01 to 04 and the proposed system: which conduct or profit rules matter most, by size of flow.
11. Evidence gaps.
12. The next most consequential question (confirm or revise Track B 06, financing design).

Plus the evidence file `data/topics/money-flows.json`.
