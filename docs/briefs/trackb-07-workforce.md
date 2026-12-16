# Track B 07 brief: workforce and capacity to absorb extra care

Written 15 December 2026. Queue item `trackb-07` in `config/topics.json`; topic id `workforce-capacity`. Follows "Investigation runs" in `CLAUDE.md`. Read first:
- `docs/research/trackb-01-zero-cost-sharing-feasibility.md` (sections 2 & 7: "Workforce and capacity, not money, are the hardest limits")
- `docs/research/trackb-01b-standardization.md` (administrative burden on clinicians)
- `docs/research/trackb-03-price-level.md` (hospital and physician payment levels)
- `docs/research/trackb-06-financing.md` (wage and labor-supply effects)

## The question

**If the US moved to universal coverage with little or no cost sharing, does it have enough clinicians, nurses, and primary care capacity to absorb extra demand without lengthening waits or cutting clinician pay—and what capacity, billing-relief, and workforce rules close the gap?**

## Why this question

Track B 01 concluded that expanding coverage and dropping deductibles adds care utilization while administrative simplification saves clinician time, making physical capacity—not just financing—the binding constraint. Both patients (waiting times) and health workers (burnout, pay equity, staffing ratios) depend on whether supply meets demand.

## Sub-questions, in priority order

1. **Current US supply and projected shortages.** Active physicians per 1,000 population, primary care vs. specialist share, registered nurses, and federal shortage projections (HRSA Health Workforce projections, AAMC, BLS) compared with OECD peer densities.
2. **Extra care utilization under universal/low cost-sharing coverage.** Measured utilization changes from the Oregon Health Insurance Experiment, Massachusetts 2006 reform, ACA Medicaid expansion, and CBO projections for single-payer wait times and demand.
3. **Clinician time freed by administrative simplification.** Measured physician and nursing hours spent on billing, prior authorization, and EHR documentation (AMA, Annals of Internal Medicine time-motion studies, Casalino et al.) and how much visit capacity simplification could recover.
4. **Training bottlenecks and scope-of-practice rules.** Medicare Graduate Medical Education (GME) residency caps, nurse practitioner / physician assistant scope-of-practice evidence, and geographic rural/primary-care maldistribution.
5. **Peer-country workforce and pay equity.** How Germany, France, Netherlands, Japan, Canada, and the UK staff primary care, pay clinicians relative to national wages (OECD data in `data/indicators/`—never restate indicators as claims), manage waiting times, and rely on foreign-trained staff.
6. **Net capacity balance.** Atlas arithmetic comparing projected utilization growth against recovered administrative hours and workforce expansion options.

## Four lenses (required)

- **Patients:** waiting times for primary care, specialists, and elective surgery; rural/underserved access.
- **Doctors and health workers:** hours freed from prior authorization/billing, workload sustainability, pay floor protection, training debt/pipeline.
- **Companies:** hospitals, independent practices, medical schools, staffing agencies.
- **Countries and taxpayers:** GME funding cost, primary-care vs. hospital-capacity trade-offs, reliance on recruiting foreign-trained clinicians.

## Sources to prefer

1. Government: HRSA, CBO, MedPAC, GAO, BLS, CMS, OECD Health Statistics text.
2. Peer-reviewed: *Health Affairs*, *JAMA*, *NEJM*, *Annals of Internal Medicine*, *BMJ*, *Human Resources for Health*.
3. Established research: Commonwealth Fund, KFF, RAND, Urban Institute, AAMC (stance noted), AMA prior-auth survey (stance noted).
4. Peer countries: European Observatory HiT/CHPs, OECD reviews, national ministries.

## Limits

- At most 12 new sources per run and 25 claims per run (`USA` up to 22, peer countries up to 4 each, `cross_country` up to 8).
- Every factual sentence cites an anchored, verified `[[claim id]]`. Atlas arithmetic is labelled.
- Never restate raw `data/indicators/` values as claims; reference indicator pages instead.

## Deliverable

`docs/research/trackb-07-workforce.md`, structured as:
1. Short answer
2. US workforce baseline vs. peers
3. How much extra demand universal coverage adds
4. How much clinician time standard billing recovers
5. Training pipelines, primary care mix, and scope-of-practice evidence
6. Peer-country staffing and pay equity lessons
7. The four lenses
8. Evidence gaps and next question (`trackb-08` benefit scope)

Plus the evidence file `data/topics/workforce-capacity.json`.
