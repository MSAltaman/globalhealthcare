# Track B 10 brief: economic return of a healthier population

Written 16 December 2026. Queue item `trackb-10` in `config/topics.json`; topic id `health-economic-return`. Follows "Investigation runs" in `CLAUDE.md`. First live Vertex AI Gemini cloud run (`agent/gemini_runner.py`). Read first:
- `docs/research/trackb-06-financing.md` (tax-distortion GDP models, employer spending share, and lost family earnings)
- `docs/research/trackb-07-workforce.md` (outpatient/preventive gains vs. capacity bottlenecks)
- `docs/research/trackb-08-benefit-scope.md` (caregiver labor supply when LTSS is covered)
- `docs/research/trackb-09-transition-path.md` (4-stakeholder equity ledger)

## The question

**How does improving population health through universal, pre-paid healthcare affect labor supply, productivity, business competitiveness, hospital capacity and pricing, and GDP—and what do US studies and peer countries establish versus leave unmeasured?**

## Why this question

Track B 06 reported Congressional Budget Office and Penn Wharton estimates showing higher payroll or income taxes could lower projected 2030 GDP by 1% to 10%. Those headline figures capture the tax-drag half of the ledger, while omitting whether better health, reduced "job lock," fewer sickness absences, freed administrative overhead, and lower acute hospital congestion partially offset fiscal costs or improve care availability and pricing. Because national GDP growth reflects many non-health forces, this investigation strictly separates **measured microeconomic and sector-level mechanisms** from unproven macro causation.

## Sub-questions, in priority order

1. **Labor supply, absenteeism, and job mobility ("job lock").** Measured effects of decoupling coverage from employment and reducing untreated chronic conditions on prime-age labor force participation, sickness absence, disability exit, entrepreneurship, and job switching in the US and peer systems (ACA/Medicaid studies, OECD/Eurostat working-age health and sickness-absence studies, PMC occupational health evaluations).
2. **Employer competitiveness and wage compensation.** How shifting $967.4B in employer health spending (and $125,340 in cumulative lost family wages documented in Track B 06) alters business unit labor costs and small-business hiring compared with peer structures in Germany, Finland (`FIN` occupational/rehabilitation insurance), Japan, the Netherlands, and Taiwan.
3. **Health outcomes -> hospital capacity, availability, and pricing.** Empirical evidence on whether expanded primary care and chronic-disease control reduce avoidable hospitalizations, emergency department strain, and acute cost growth—improving physical bed/appointment availability and tempering future medical price pressure.
4. **Reconciling the GDP ledger (tax drag vs. health and productivity offsets).** CBO dynamic model channels (negative tax wedge on labor/capital vs. positive longevity, labor productivity, caregiver paid-hour gains, and freed non-clinical administrative resources), WHO/OECD *Economics of Prevention* analyses, and peer country trajectories showing what can vs. cannot be claimed empirically.
5. **Cross-country indicators to track.** Evaluate candidate official statistics (Healthy Life Expectancy / HALE, prime-age `25–54` labor force participation, sickness/disability absence) for future `$0` refresh in `indicators.yml`.

## Guardrails (critical for cold review)

- **No macro overclaiming:** Never state "universal healthcare raised Country X's GDP by Y%" unless a peer-reviewed causal design isolates that exact parameter with its confidence interval and assumptions intact.
- **Exact definitions:** Always distinguish absenteeism (missed workdays), presenteeism (at-work productivity loss), labor force participation, and taxable wage pass-through.

## Four lenses (required)

- **Patients and workers:** health-driven income stability, fewer lost workdays, freedom to change jobs or start businesses without losing insurance, caregiver labor hours.
- **Doctors and health workers:** shift from acute crisis/ED salvage toward manageable chronic primary care, freeing bed/appointment availability.
- **Companies:** predictable compensation planning vs. rising health benefit premiums, reduced absenteeism/turnover, level playing field for small firms.
- **Countries and taxpayers:** dynamic fiscal offsets (broader tax base from healthier, active workers and lower preventable acute care) weighed transparently against tax-rate efficiency costs.

## Preferred sources (open-access reachable in Cloud Run)

- Europe PMC open-access health economics and public health journals (`OPEN_ACCESS:Y`, e.g., *Health Affairs Scholar*, *PLOS Medicine*, *BMJ Open*, *BMC Health Services Research*, *SSM - Population Health*, *European Journal of Public Health*).
- OECD / WHO *Health at a Glance* & *Economics of Prevention* publications; CBO Working Paper 2022-02 & May 2022 testimony (`cbo-testimony-nlm` in GCS cache).
- Peer-country institutional sources for `DEU`, `FIN`, `JPN`, `NLD`, `TWN`.
