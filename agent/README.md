# Research agent on Google Cloud

The container that runs one research run per Cloud Run job execution. It replaces
the Claude scheduled task "Healthcare Atlas research run", using the same
prompt (`prompt.md`) and the same procedure (`CLAUDE.md`).

| Piece | Where |
|---|---|
| Image | `Dockerfile`: Python 3.12, Node 22, Claude Code (pinned), git, GitHub CLI |
| Run wrapper | `run.py`: signs in to GitHub, clones, runs Claude headless, logs usage |
| Prompt | `prompt.md` |
| Claude Code settings | `settings.json`: denies pushing to main, force-pushing and merging |
| Infrastructure | `infra/terraform/modules/agent` (job, schedule, secret, bucket, alert) |
| Build and deploy | `.github/workflows/agent.yml` |

**Models:** Sonnet 5.5 drafts (`ANTHROPIC_MODEL`); the support review is an Opus 5.5
subagent (`ANTHROPIC_DEFAULT_OPUS_MODEL`), both on Vertex AI's global endpoint and
billed to `healthcare-atlas-prod`. The job's service account signs in to Vertex; no
API key exists.

**Provider switch:** `research_model_provider` in `envs/prod/terraform.tfvars`.
`vertex` bills through Google and needs Vertex AI quota for Claude
(`research_vertex_region` picks the endpoint: global, us, eu or a region). `anthropic`
bills through Anthropic with an API key stored by hand in the `anthropic-api-key`
secret; set a monthly spend limit on the key at console.anthropic.com as well.
Model IDs and prices are the same either way.

**GitHub:** a fine-grained token limited to this repository (Contents and Pull
requests: read and write), stored by hand in the `github-token` secret.

**Cost controls**, from the inside out:

1. **Per run:** Claude Code stops at `MAX_BUDGET_USD` (default $8, its own
   estimate at list price) or after 45 minutes. The job is killed at 50 minutes.
2. **Per month:** before starting, `run.py` adds up this month's runs in
   `gs://<project>-source-cache/ledger/<YYYY-MM>.json`. If that total plus one more
   run's cap would pass `MONTHLY_CAP_USD` (default $40), it logs an `ERROR` (which
   emails you) and exits without calling Claude. A run that ends without a cost
   figure is booked at its full cap. Every run goes through this check, whether it
   was scheduled or started by hand.
3. **Runs per night:** at most 3 scheduled runs (1:03, 2:03, 3:03 Chicago), and the
   schedule stays paused until you unpause it.
4. **Google budget:** the project budget emails you at 50, 90 and 100%. It warns but
   doesn't stop spending; the two caps above are what stop runs.

Both caps are Terraform variables (`max_budget_usd`, `monthly_cap_usd` in
`modules/agent`), so raising them is a reviewed one-line PR. The estimates use
Anthropic list prices; check them against Cloud Billing after the pilot.

**Logs:** Cloud Logging, job `research-agent`. Each run logs `research run starting`,
one line per tool call, and a final `research run finished` line with
`model_usage` (tokens by model) and `cost_usd_estimate`. Any `ERROR` line emails the
alert address. The full transcript is kept in `gs://<project>-source-cache/runs/`
for 7 days.

Try the image locally (no Claude call):

```
docker build -f agent/Dockerfile -t research-agent agent/
docker run --rm -e DRY_RUN=1 -e GITHUB_TOKEN=unused research-agent
```
