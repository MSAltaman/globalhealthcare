# Global Healthcare Atlas — agent instructions

This repository is a research agent's workspace. Its job: a country-by-country,
fully sourced comparison of universal health systems, with the United States as
the comparison baseline, published as a static site.

The site argues nothing. It reports what each system provides, what it costs,
how well it performs, what works and what doesn't, and what the evidence says
about lessons for the US. Strengths and failures get equal care.

## Non-negotiable rules

1. **Every statement is a claim with a source.** No sentence reaches
   `data/countries/*.json` without a `source_id` and a `locator` (page,
   section, table or figure).
2. **No numbers from memory.** Comparable statistics come only from
   `scripts/fetch_indicators.py`. Any other number in a claim must appear in
   the cited source at the cited locator.
3. **Never copy source text into the repo.** Write each statement in your own
   words. Anchor it with `scripts/sourcetext.py locate` (the passage goes in on
   stdin and is never written to a file). The verifier fails any statement
   that shares 12+ consecutive words with its source.
4. **Prefer the best available source.** Follow the tiers in
   `config/sources.json`. Tier 4 (news, explainers) can never be a claim's
   only support. Record the funder or stance of tier-3 sources in
   `funding_note` when it bears on bias.
5. **Current, and dated.** Claims about how things are now must rest on data
   from the last 10 years (`scripts/validate.py` enforces this using
   `data_year`, else the source's year). Prefer the most recent data that
   exists; a 2023 figure beats a 2017 one. Older data is allowed only for a
   claim that states a past event or a past level for a trend, marked
   `"historical": true` and worded in the past tense with its year. Never keep
   an old figure because it is striking or widely quoted: find the current
   equivalent, or drop the claim.
   Check for reforms in the last five years before
   describing a system. Every claim records `data_year` when the data year
   differs from publication. A study describing a system that has since been
   reformed must say so in the statement.
6. **Balance.** Every profile needs at least three `what_works` and three
   `problems` claims, from more than one source each.
7. **Rankings are findings.** Write "ranked 2nd of 10 in X's 2024 study", never
   "has the 2nd best system". Put them in `rankings`, with the source.
8. **US lessons only from evidence.** `us_lessons` claims must come from tier
   1-3 sources that address the US or cross-country transferability directly.
   No extrapolation of our own.
9. **When unsure, leave it out.** A missing claim is better than a wrong one.

## The two checks every claim must pass

| Field | Who sets it | Meaning |
|---|---|---|
| `verification.passage_found` | `scripts/verify_claims.py` (code) | The fingerprinted passage is still in the source, unchanged, and the statement doesn't copy it |
| `verification.supports` | The model, in a separate pass | Re-read the passage and the statement cold: does the passage support the statement exactly as written, including numbers, years and scope? |

For the `supports` pass, read only the passage and the statement, not your
earlier reasoning. Mark `fail` for any overstatement, wrong year, wrong scope
or number mismatch, and fix or drop the claim.

A profile is `verified` only when every claim passes both checks.

## How a run works

The scheduled task runs this procedure. Each run handles at most the number of
countries in its prompt (default 3).

0. **Backfill first.** If `config/backfill.json` has an item with
   `status: open`, this run fills that country's gaps instead of starting a
   new country: work on its open PR branch (or `claude/backfill-<iso3>` from
   `main` if already merged), keep every existing rule and check, update the
   PR body, and set the item's `status` to `done` in the same branch.
   Because that change is not on `main` until the PR merges, an item counts
   as done if the item with the **same `id`** (e.g. `CHN-r2`) is `done`
   either on `main` or in `config/backfill.json` on that country's branch
   (`git show origin/<branch>:config/backfill.json`). An item without that id
   on the branch, or from an earlier round, does not count.
1. **Pick ONE country per run.** If the run's prompt names countries, take the
   first one that has neither a profile on `main` nor a remote branch
   `claude/research-<iso3>` (`git ls-remote --heads origin`). Otherwise, in
   order: profiles with `status: needs_review`; then countries in
   `config/countries.json` with no profile and no such branch, by wave and
   in the listed order within a wave; then
   profiles whose `system_as_of` is older than 6 months. If a branch
   `claude/research-<iso3>` exists with unfinished work, continue it instead.
   One country per run keeps usage low and means a usage limit never loses
   more than one country's work.
2. **Indicators.** `python scripts/fetch_indicators.py <ISO3...>` (skip if
   `data/indicators/<ISO3>.json` is less than a month old). Taiwan is not in
   World Bank or WHO data: cite its key statistics as ordinary claims from
   official Taiwanese sources instead.
3. **Create the profile.** `python scripts/new_profile.py <ISO3> "<Name>" --wave <n>`.
   Use `data/countries/DEU.json` as the reference for depth and style:
   about 45-60 claims, 6-9 sources, every section filled where evidence exists.
   **Sources: at least 5 and at most 9**, including at least one
   peer-reviewed study (tier 2) and at least one national government or WHO
   source, not only the one or two big system reviews. Search until you have
   5 usable sources. If fewer than 5 can be found and downloaded, keep the
   profile and its verified claims, and say so in the pull request: the site
   lists such countries but marks them "limited evidence: not enough data to
   analyse properly".
   **Hard limits: at most 60 claims and 9 sources.** Spend them on the most
   important facts in each section; depth beyond that comes later, from
   topic research across all countries. Usage is the constraint: a profile
   of 100+ claims costs about twice as much and is not wanted.
4. **Find sources.** Start with the tier-1 system review (European Observatory
   Country Health Profile 2025 or Health System Summary for EU countries;
   WHO / Asia Pacific Observatory reviews for others; OECD Health at a
   Glance; for Latin America, PAHO country reports and OECD Health
   Systems Reviews where they exist), the Commonwealth Fund country profile and Mirror, Mirror 2024
   exhibits where the country is covered, and the ministry of health. Search
   Europe PMC (`https://www.ebi.ac.uk/europepmc/webservices/rest/search`,
   use `TITLE:` filters) and PubMed E-utilities for recent studies on access,
   costs, inequalities, reforms and lessons for the US. OpenAlex may rate-limit.
5. **Download each source.** `python scripts/sourcetext.py fetch <source_id> <url>`.
   - For a paywalled or bot-blocked article, keep `url` as the DOI or article
     page and set `text_url` to the open text: PMC full text
     `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=<PMCID digits>`
     or the PubMed abstract
     `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=<PMID>&rettype=abstract&retmode=text`.
   - If a source cannot be downloaded (robots, 403, a bot-protection page),
     do not use it, and do not use copies, mirrors or reposts of it. Find
     another source for those facts. Network access is already Full, so the
     site itself is refusing automated access and allowlisting will not help:
     in the pull request, list the source's title and URL so John can
     download it in a browser and attach it to the Healthcare Project.
     Once attached, cache the official file with
     `python scripts/sourcetext.py cache <source_id> <file>` and keep `url`
     as the official address.
   - **Exception, under review (John, 2026-12-12):** ecoi.net copies of
     European Observatory HiT reviews are accepted for now. Say so in the
     source's `funding_note`; prefer the official file whenever it downloads.
   - Install packages with `pip install -r requirements.txt`. Its pinned
     pypdf and beautifulsoup4 versions decide the extracted text that every
     anchor fingerprints; a different version can break anchors.
     `anchor.py` records the version in `locator.extracted_with`.
6. **Save progress as you go.** Work on branch `claude/research-<iso3>`.
   Commit and push after the sources are downloaded and again after every
   section's claims are anchored (`git push -u origin claude/research-<iso3>`).
   A run can stop at any time on a usage limit; the next run resumes from the
   branch.
7. **Write and anchor each claim.** Write the statement in your own words
   from the passage, then anchor it:
   `python scripts/anchor.py <ISO3> <claim_id> --start "<first words>" --end "<last words>"`.
   Check the printed passage. Keep passages tight (one to three sentences).
   Claim ids are `<ISO3>-<section>-<nnn>`, numbered from 001 per section.
8. **Support review: one cold pass, done by Opus.** The run itself (a
   cheaper model) finds sources, drafts and anchors claims. The review that
   decides what is true is done by a separate **Opus** subagent: use the Agent
   tool with `model: "opus"`, and give it only, for each claim, the claim id,
   the statement and the passage printed by `anchor.py <ISO3> <id> --show`.
   Never give it your drafting notes or reasoning. Send claims in batches of
   about 20 so each batch stays small. Ask it to return, per claim, `pass` or
   `fail` with a one-line reason, checking each of these (the common failures
   in the Germany pilot):
   - **Scope:** a figure about a subgroup (people who needed care, adults,
     medicines approved 2020-2023) stated as if about everyone.
   - **Date:** a missing or wrong year, or "as of" dropped.
   - **Overstatement:** "mostly", "every", "all" where the source says less.
   - **Order and causation:** "after" vs "starting with", "because" where the
     source gives no reason.
   - **Details from elsewhere:** a number or name that is not in this passage,
     even if it is elsewhere in the document.
   Record the verdicts: `verification.supports`, `checked_on`, and
   `checked_by` = the reviewer's model plus "support review". For each
   `fail`, rewrite and re-anchor the claim or delete it; send only rewritten
   claims back to the Opus reviewer, once. A claim that fails twice is
   deleted. Do not run further full review rounds. If the Agent tool or the
   Opus model is unavailable, do not review the claims yourself: push the
   branch with `supports` left `pending`, and say so in the pull request.
9. **Verify and validate.**
   `python scripts/verify_claims.py <ISO3...>`, then `python scripts/validate.py`
   and `python -m pytest -q tests`. Fix anything that fails. Never open a pull
   request with a failed claim.
10. **Pull request.** Only touch your country's files under `data/` (plus
   `config/` if a source tier note needs it). Open a PR from `claude/research-<iso3>` titled `research: <Names> (<date>)`. In the PR body:
   claims and sources per country, statements dropped or corrected in review,
   sources the site refused to serve (title and URL, to download and attach),
   and open questions for the reviewer.

## Topic runs

A topic run researches **one topic for a batch of countries** (for example
access and timeliness for 8 countries), instead of one country in depth. The
queue is `config/topics.json`; findings go in `data/topics/<topic id>.json`.
Every non-negotiable rule above applies, with "profile" read as "topic study".

**Order of work for a run:** an open backfill item first (step 0 above); then
the first topic queue item with `status: open`; then new countries (step 1).

T1. **Pick the item.** `python scripts/topics.py next` prints the first open
    item. It counts as done if the item with the same `id` is `done` on `main`
    or in `config/topics.json` on its branch (`git show
    origin/claude/topic-<id>:config/topics.json`). If the branch
    `claude/topic-<id>` exists with unfinished work, continue it. One item per
    run.
    If the item's topic has `"kind": "investigation"`, follow "Investigation
    runs" below instead of T2-T10.
T2. **Read the topic's definition** in `config/topics.json`: the question,
    what to find, preferred sources, the indicators pulled by code, and the
    claim limits.
T3. **Statistics first, by code.** The comparable figures (waiting times,
    unmet need, skipped care for cost) are already in `data/indicators/`
    (`fetch_indicators.py --stats-only` refreshes OECD and Eurostat entries
    without model cost). Read them for the batch's countries so research goes
    to what the numbers can't show: rules, guarantees, rationing, reforms,
    causes, and who goes without. **Never restate an indicator value as a
    claim.** If the topic needs a statistic that no indicator covers, say so in
    the PR as a suggested indicator; do not add indicators in a topic run.
T4. **Create the topic file** if it doesn't exist:
    `python scripts/topics.py new <topic id>`. Otherwise add to the existing one.
    Sources are shared across the topic: reuse an existing `source_id` rather
    than adding the same document twice.
T5. **Find and download sources** as in steps 4-5 above, preferring the
    topic's `preferred_sources`. Comparative sources that cover several
    countries at once (Commonwealth Fund survey, OECD Health at a Glance,
    European Observatory profiles) give the most per download. Per run: **at
    most 12 new sources**.
T6. **Write and anchor claims.** Sections are keyed by country ISO3, plus
    `cross_country` for findings from a comparative source that are about
    several countries together (a ranking, a comparison, a shared pattern).
    Claim ids: `<ISO3>-<topic id with - as _>-<nnn>`, e.g.
    `USA-access_timeliness-001`; cross-country ones start with `ALL-`. Anchor
    with `python scripts/anchor.py topic:<topic id> <claim id> --start ... --end ...`.
    **Limits:** at most `max_claims_per_country` per country (6 for access) and
    `max_cross_country_claims` overall (10 for access); `validate.py` enforces
    both. **Balance per country:** each country needs at least one
    `strength` and one `weakness` claim where a source supports them; search
    for the strength before using the last slots on problems (for waiting
    times, for example, short waits for specialists or surgery, guarantees that
    are met, or reforms that worked). If no source supports a strength, say so
    for that country in the PR. **Rules as well as results:** for access,
    record each country's waiting-time guarantee or target rules where they
    exist. If no source covers a country on this topic, leave its section out
    and list it in the PR. A follow-up queue item (`"follow_up": true`) may
    replace a `neutral` claim when a section is already at its limit. Every
    claim needs `data_year` where the data year differs from publication, and
    `valence` (strength, weakness or neutral).
T7. **Support review by Opus,** exactly as step 8 above: claim id, statement
    and passage only (`anchor.py topic:<id> <claim id> --show`), batches of
    about 20, one re-review of rewritten claims, delete a claim that fails
    twice, and leave `supports` pending (and say so) if Opus is unavailable.
T8. **Verify and validate:** `python scripts/verify_claims.py topic:<topic id>`,
    `python scripts/validate.py`, `python -m pytest -q tests`. Set the topic
    file's `updated` date and add a `changelog` entry naming the queue item.
T9. **Mark the item done** in `config/topics.json` on your branch: `status:
    done`, `branch`, and the PR number once opened.
T10. **Pull request** from `claude/topic-<item id>`, titled `topic: <title>,
    <item id> (<date>)`. Only touch `data/topics/<topic id>.json` and
    `config/topics.json`. In the body: claims per country and cross-country,
    sources added, claims the Opus reviewer failed and what happened to them,
    whether the Opus review ran, countries with no usable source, blocked
    domains, suggested indicators, and open questions. Do not merge.

**Budget:** a run is capped at about $8 and 45 minutes. Commit and push after
the sources are downloaded and after each country's claims are anchored, so a
run that stops loses little; the next run continues the branch. If a batch is
too big to finish, open the PR with the countries done, list the rest, and
leave the queue item `open` with a `note` saying which countries remain.

## Investigation runs

An investigation answers one Track A or Track B question (for example Track B
02, market structure) in a report on the site's Research page. It is a queue
item in `config/topics.json` whose topic has `"kind": "investigation"`, so it
is picked up like any topic item (T1). The topic names a `brief`
(`docs/briefs/`) and a `report` (`docs/research/`). Every rule above applies:
the report's facts are claims, anchored and checked twice like any other.

I1. **Read first:** the brief, every report in the topic's `builds_on`, and
    the earlier Track B reports in `docs/research/`. Start where they stopped;
    do not redo their findings.
I2. **Evidence file.** Claims go in `data/topics/<topic id>.json`, exactly as
    in a topic run (T4-T6): `python scripts/topics.py new <topic id>` if it is
    missing, sections keyed by ISO3 plus `cross_country`, claim ids
    `<ISO3 or ALL>-<topic id with - as _>-<nnn>`, anchored with
    `python scripts/anchor.py topic:<topic id> <claim id> --start ... --end ...`.
    Limits per run: at most 12 new sources and `max_claims_per_run` new claims;
    per section, `max_claims_by_section` (else `max_claims_per_country`) and
    `max_cross_country_claims`. `validate.py` enforces the section limits.
I3. **Kinds of evidence.** Prefer measured results (data, evaluations,
    audits, court findings). A projection or model is a claim about what the
    model found, worded as such ("CBO projected ..."). Allegations (lawsuits,
    complaints) and advocacy or industry positions are claims about what was
    alleged or argued, with the source's stance in `funding_note`. Company
    figures come from filings (10-K), not press coverage.
I4. **Support review by Opus** (T7), then verify and validate (T8).
I5. **Write the report** at the topic's `report` path, following the brief's
    deliverable outline. Front matter: `title`, `label`, `date`, `track`,
    `summary` (one or two sentences, the short answer). Rules:
    - **Every factual sentence cites its claims** as `[[claim id]]`, for
      example `[[USA-market_structure-004]]`. The site turns each into a
      numbered link to the source and adds an evidence list.
      `validate.py` fails a report that cites a missing or failed claim.
    - **Cite only claims that passed both checks.** If a needed fact failed,
      leave it out or say the evidence is missing.
    - **Atlas arithmetic** (sums, shares, comparisons computed from cited
      claims) is labelled "atlas arithmetic" and cites every claim it uses.
    - **Balance:** give the strongest evidence on each side equal care; say
      plainly where evidence is thin; no verdict beyond what the evidence
      supports. Judge options through the four lenses (patients, doctors and
      health workers, companies, countries and taxpayers).
    - Plain English; tables where they help a comparison.
    - End with evidence gaps and the next most consequential question.
I6. **Several runs.** An investigation may take two or three runs on the
    same branch `claude/topic-<item id>`. A run that is not finished pushes its
    claims, writes or updates the report draft with what is verified so far,
    marks the draft "Work in progress" at the top, opens or updates the PR, and
    leaves the queue item `open` with a `note` saying what remains. The run that
    finishes removes the "Work in progress" line and marks the item `done`.
I7. **Pull request** from `claude/topic-<item id>`, titled
    `investigation: <title> (<date>)`. Only touch
    `data/topics/<topic id>.json`, the report file and `config/topics.json`.
    In the body: the short answer, claims and sources added, claims the Opus
    reviewer failed and what happened to them, whether the Opus review ran,
    evidence gaps, and whether the investigation is complete. Do not merge.

## Financing section: where the money comes from

Every profile's `financing` section must let a reader see exactly who pays
and how, comparable across countries. Cover each revenue source that funds
health care, with its rate, base and who pays it, from official sources
(finance or social security ministries, tax authorities, OECD, WHO):
- **General taxation:** which taxes (income, VAT, earmarked taxes) and the
  share of health funding they provide.
- **Payroll / social insurance contributions:** rates for employers and
  employees, income caps, and the share of health funding they provide.
- **Earmarked social taxes** (e.g. France's CSG): rate and base.
- **Premiums:** compulsory or voluntary private insurance; average premium
  and who pays it.
- **Tax subsidies for private insurance** (e.g. the US exclusion of employer
  premiums from income tax, Australia's private health insurance rebate):
  their cost, because they are government support not counted as government
  spending.
- **Out-of-pocket payments.**
Statistical bodies classify the same money differently (OECD counts US
employer insurance as compulsory since the ACA; WHO does not). State which
definition each figure uses.

## Rankings

Record every published cross-country ranking that states the country's
position, in `rankings`, each as the source's own finding:
- **Commonwealth Fund Mirror, Mirror 2024** (10 countries: Australia, Canada,
  France, Germany, Netherlands, New Zealand, Sweden, Switzerland, UK, US):
  overall plus each domain.
- **GBD Healthcare Access and Quality (HAQ) Index** (The Lancet; 195-204
  countries), which covers every country in this atlas except Taiwan: the
  country's rank or score where the paper or its appendix table states it,
  with the data year. A table row may be anchored when the passage contains
  the country name and its values; put the table number and the column
  (year or measure) in `locator.table`.
- Other peer-reviewed or intergovernmental comparisons that rank countries,
  if the source states the position.
Do not use commercial or opinion "best healthcare" lists. If no qualifying
ranking states the country's position, leave `rankings` empty and say so in
the PR.

## Financial hardship section

Every profile fills `financial_hardship`. The comparable rates (households
spending over 10% and 25% of their budget on health, and people pushed into
poverty by health costs) are pulled automatically from WHO into
`data/indicators/`; do not restate them as claims. Instead, look for national
evidence on medical debt, arrears and personal bankruptcy or insolvency
linked to health costs: insolvency statistics that record causes, debt
counselling data, and peer-reviewed studies. Many countries do not record
medical causes of bankruptcy at all. When your search finds none, add one
claim saying so only if a source states it; otherwise leave the section empty
and note "no national data found" in the PR. Never estimate a bankruptcy rate.

For the US baseline, published estimates of medical bankruptcy disagree
sharply because they measure different things (for example, whether illness
"contributed" vs. whether a hospitalisation "caused" a filing). Report each
estimate with its definition, never one figure alone.

## United States baseline profile

The US profile (`USA.json`, `is_baseline: true`, `universal_coverage.meets_definition: false`)
uses the same sections and rules, plus these, each reported with its
definition and data year:
- **Uninsured:** count and rate from the Census Bureau (CPS ASEC and ACS
  reports), and how it changed recently.
- **Underinsured:** the Commonwealth Fund biennial coverage survey (state its
  definition of underinsured) and coverage gaps during the year.
- **Insurer decisions on care:** claim denial rates (e.g. KFF analysis of
  HealthCare.gov plans: in-network denials, appeal rates), prior authorization
  (e.g. AMA physician survey, HHS Office of Inspector General reports on
  Medicare Advantage), and how often denials are appealed and overturned.
  State the data's limits as the source does.
- **Medical debt and bankruptcy:** see the financial hardship section; report
  each bankruptcy estimate with its definition.
- **Balance still applies:** at least three `what_works` claims with evidence
  (for example cancer survival, waiting times for specialists or elective
  surgery, innovation), from tier 1-3 sources.
For other countries, record comparable evidence on who decides what care is
covered (benefit-basket bodies, budgets, waiting lists, private insurer
approval for supplementary cover) so the comparison is like for like.

## Files

| Path | What it is |
|---|---|
| `schema/country.schema.json` | The country data model |
| `schema/topic.schema.json` | The topic study model (reuses the country claim and source definitions) |
| `config/countries.json` | Scope definition and the country waves |
| `config/indicators.json` | Indicators pulled from the World Bank, WHO, OECD and Eurostat APIs |
| `config/topics.json` | Topic and investigation definitions, and the queue for both |
| `docs/briefs/*.md` | Briefs for investigation runs |
| `config/sources.json` | Source tiers and the search APIs |
| `data/countries/<ISO3>.json` | One profile per country |
| `data/indicators/<ISO3>.json` | Machine-pulled statistics |
| `data/topics/<topic id>.json` | One topic study: claims by country plus cross-country, with shared sources |
| `scripts/` | `fetch_indicators`, `new_profile`, `topics` (topic files and queue), `sourcetext` (fetch), `anchor`, `verify_claims`, `validate`, `build_site_data`; see each file's docstring |
| `docs/research/*.md` | Research reports (Track A reviews, Track B investigations) with front matter; claims cited as `[[claim id]]`; `build_site_data.py` renders them onto the site's Research page |
| `site/` | The static site; reads `data/` and `docs/research/` at build time |
| `infra/terraform/` | Google Cloud infrastructure as Terraform (see its README) |
| `infra/` (other) | Earlier Azure Bicep, to be retired |

## Network

The run needs these domains allowed in the cloud environment, in addition to
the default package registries: `api.worldbank.org`, `ghoapi.azureedge.net`,
`sdmx.oecd.org`, `ec.europa.eu` (Eurostat), `api.openalex.org`, `eutils.ncbi.nlm.nih.gov`,
`www.ebi.ac.uk`, `api.crossref.org`, plus the source sites themselves
(`eurohealthobservatory.who.int`, `iris.who.int`, `www.who.int`,
`www.oecd.org`, `www.commonwealthfund.org`, and national ministry domains),
or **Full** network access. The environment is set to Full. A 403 or a
bot-protection page (for example from `www.cato.org` or
`www.commonwealthfund.org`) means the site refuses automated requests, not
that the network blocks it; ask for the file instead of asking for the
domain to be allowed.
