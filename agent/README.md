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

**GitHub:** a fine-grained token limited to this repository (Contents and Pull
requests: read and write), stored by hand in the `github-token` secret.

**Limits per run:** Claude stops at 45 minutes or `MAX_BUDGET_USD` (default $15,
Claude Code's own estimate at list price), whichever comes first. The job is
killed at 50 minutes.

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
