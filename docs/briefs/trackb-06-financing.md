# Track B 06 brief: financing design: which taxes, and who pays more

Written 11 December 2026. Queue item `trackb-06` in `config/topics.json`; topic id `financing-design`. The run follows "Investigation runs" in CLAUDE.md. Scoped to **one run, two at most**. Read first:
- `docs/research/trackb-01-zero-cost-sharing-feasibility.md` (section 8, "Choose the financing deliberately") and `docs/research/trackb-01b-standardization.md`: how much money a reform would need to raise.
- `docs/research/trackb-05-money-flows.md`: where today's money goes.
- The financing sections of the country profiles (`data/countries/*.json`, section `financing`) for DEU, FRA, NLD, CHE, CAN, GBR, JPN, AUS, TWN. **Cite or reuse what is there; do not redo it.** Indicators in `data/indicators/` are not claims.

## The question

**If the US replaced most private premiums and out-of-pocket costs with public financing, which revenue sources could raise the money, who would pay more and who would pay less than today, and what do peer countries and the evidence show about the economic effects of each choice?**

## Why this question

Track B 01 found that the choice of tax changes the economic effects, and listed financing as its own question. Today the US already pays for care through hidden routes: employer premiums that come out of wages, the tax exclusion for employer coverage, Medicare payroll tax, and general revenue. A reform moves money between these routes. Households, employers and taxpayers need to see who gains and who loses before any design is credible.

## Sub-questions, in priority order

1. **How the US pays today.** Shares of national health spending by source (CMS NHE "sponsors": households, businesses, federal, state and local government); the cost of the tax exclusion for employer coverage (JCT or CBO tax expenditure estimates); the Medicare payroll tax rate and base; evidence that employer premiums are paid out of wages (peer-reviewed or CBO).
2. **Who bears today's costs, by income.** Studies of how premiums, out-of-pocket costs and taxes for health fall across income groups (progressivity), for example Commonwealth Fund, Urban Institute, RAND, peer-reviewed incidence studies.
3. **Financing options and their modelled effects.** CBO's 2020-2022 single-payer and financing work (payroll tax vs income tax vs other options, effects on GDP and employment); state-level analyses where they exist (for example RAND or Urban models for state single-payer bills). Each worded as a model, with its assumptions.
4. **Peer countries: the mix and the split.** For Germany, France, the Netherlands, Switzerland, Canada, the UK, Japan and Taiwan: the main revenue sources (payroll contribution rates and caps, earmarked taxes such as France's CSG, community-rated premiums with income-related subsidies, general taxation), and who pays (employer/employee split). Reuse profile claims; add only what is missing.
5. **Lessons from changes.** Measured effects of financing changes abroad (for example France's shift from payroll contributions to CSG, the Dutch 2006 reform's premium-plus-payroll split, Taiwan's supplementary premium), and US state experience (Vermont's abandoned single-payer plan, Colorado's 2016 ballot measure) as findings or labelled positions.
6. **Who pays more, who pays less.** Using cited evidence only: for each main option, which households, employers and governments the evidence says would pay more or less than today. Atlas arithmetic, labelled, citing every input.

## Four lenses (required, brief)

- **Patients and households:** net change by income, counting premiums and out-of-pocket costs that disappear.
- **Doctors and health workers:** wage effects where employer premiums turn into taxes.
- **Companies:** employers that pay premiums now, those that don't, small businesses; insurers.
- **Countries and taxpayers:** federal and state budgets, the tax exclusion, economic effects (CBO).

## Sources to prefer

1. Government: CMS (NHE), CBO, JCT, Treasury, Census, GAO; state fiscal analyses.
2. Peer-reviewed: Health Affairs, JAMA, NEJM, Journal of Public Economics, Milbank Quarterly.
3. Established research: Urban Institute, RAND, Commonwealth Fund, KFF, Tax Policy Center, Brookings, AEI, Cato (stance noted).
4. Peer countries: European Observatory, OECD (including Revenue Statistics), WHO, national ministries and social security bodies.

Sources a site refuses to serve: list title and URL in the PR so John can attach them (CLAUDE.md, as changed in #60).

## Limits

- At most 10 new sources and 20 claims per run (USA up to 12, each peer country up to 2, cross-country up to 4). One run is the goal; a second only if needed.
- Every fact in the report cites an anchored, verified claim. Atlas arithmetic is labelled.
- Models are claims about what the model found; positions are labelled with the source's stance.

## Deliverable

`docs/research/trackb-06-financing.md`, structured as:

1. Short answer: the realistic financing options and who would pay more or less.
2. How the US pays today, and who bears it.
3. Financing options and their modelled effects.
4. Peer countries: the mix and the split (a table).
5. Lessons from financing changes.
6. Who pays more, who pays less (atlas arithmetic).
7. The four lenses.
8. Evidence gaps and the next question (confirm or revise Track B 07, workforce and capacity).

Plus the evidence file `data/topics/financing-design.json`.
