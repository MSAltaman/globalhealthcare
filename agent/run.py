"""One research run, as a Cloud Run job execution.

Supports:
  - MODEL_PROVIDER="vertex_gemini" (default): 3-stage async Vertex AI Gemini
    runner (agent/gemini_runner.py) using local FTS5 indexing & cold isolation wall.
  - MODEL_PROVIDER="vertex" or "anthropic": legacy headless Claude Code CLI mode.

Settings, all from the job's environment:
  GITHUB_TOKEN          required; never logged
  MODEL_PROVIDER        "vertex_gemini" (default), "vertex", or "anthropic"
  ATLAS_REPO            default MSAltaman/globalhealthcare
  MAX_BUDGET_USD        per-run spending cap (default 4)
  MONTHLY_CAP_USD       month-to-date cap across all runs (default 15). A run
                        starts only if month-to-date spend plus its own cap
                        fits under this. Spend is kept in the ledger below.
  RUN_TIMEOUT_SECONDS   stop run this long after start (default 2700), so
                        the usage summary is still logged before the job's own
                        timeout kills the container
  PREFERRED_COUNTRIES   optional ISO3 list, e.g. "MEX ARG"
  SOURCE_CACHE_BUCKET   bucket for source cache, FTS5 indexes, transcripts and
                        the spending ledger (ledger/<YYYY-MM>.json). Required
                        unless DRY_RUN=1.
  DRY_RUN=1             clone and print configuration, without calling any model
"""
import asyncio
import datetime
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = os.environ.get("ATLAS_REPO", "MSAltaman/globalhealthcare")
WORK = Path("/work/globalhealthcare")
PROMPT = Path(__file__).with_name("prompt.md")
EXECUTION = os.environ.get("CLOUD_RUN_EXECUTION", "local-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S"))


def log(severity, message, **fields):
    """One structured log line. Cloud Logging reads severity and message."""
    print(json.dumps({"severity": severity, "message": message, "execution": EXECUTION, **fields}), flush=True)


def sh(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def build_prompt():
    prompt = PROMPT.read_text()
    preferred = re.findall(r"\b[A-Z]{3}\b", os.environ.get("PREFERRED_COUNTRIES", "").upper())
    if preferred:
        prompt += "\nPreferred countries: " + " ".join(preferred) + "\n"
    return prompt


def describe_tool(block):
    """A short, safe description of a tool call for the progress log."""
    name = block.get("name", "?")
    args = block.get("input") or {}
    detail = args.get("description") or args.get("file_path") or args.get("url") or args.get("query") or ""
    if name == "Agent":
        detail = f"{args.get('model', '')} {args.get('description', '')}".strip()
    return name, str(detail)[:160]


def summarise_usage(per_message):
    """Fallback when the run ends without a result event: sum usage by model."""
    totals = {}
    for model, usage in per_message.values():
        t = totals.setdefault(model, {"inputTokens": 0, "outputTokens": 0, "cacheReadInputTokens": 0, "cacheCreationInputTokens": 0})
        t["inputTokens"] += usage.get("input_tokens", 0)
        t["outputTokens"] += usage.get("output_tokens", 0)
        t["cacheReadInputTokens"] += usage.get("cache_read_input_tokens", 0)
        t["cacheCreationInputTokens"] += usage.get("cache_creation_input_tokens", 0)
    return totals


def upload(local, name):
    bucket = os.environ.get("SOURCE_CACHE_BUCKET")
    if not bucket:
        return None
    try:
        from google.cloud import storage

        blob = storage.Client().bucket(bucket).blob(f"runs/{name}")
        blob.upload_from_filename(str(local))
        return f"gs://{bucket}/runs/{name}"
    except Exception as exc:  # a lost transcript must not fail the run
        log("WARNING", "transcript upload failed", error=str(exc)[:300])
        return None


def month_key():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")


def ledger_blob():
    from google.cloud import storage

    return storage.Client().bucket(os.environ["SOURCE_CACHE_BUCKET"]).blob(f"ledger/{month_key()}.json")


def read_ledger():
    """(entries, generation) for this month; generation 0 when there is none yet."""
    blob = ledger_blob()
    if not blob.exists():
        return {"runs": []}, 0
    blob.reload()
    return json.loads(blob.download_as_text()), blob.generation


def record_spend(entry):
    """Add one run to the ledger, retrying if another run wrote at the same time."""
    from google.api_core.exceptions import PreconditionFailed

    for _ in range(5):
        ledger, generation = read_ledger()
        ledger["runs"].append(entry)
        try:
            ledger_blob().upload_from_string(json.dumps(ledger, indent=1), content_type="application/json",
                                             if_generation_match=generation)
            return
        except PreconditionFailed:
            time.sleep(2)
    log("ERROR", "could not record this run's spend in the ledger", entry=entry)


def month_to_date(ledger):
    return round(sum(r.get("cost_usd", 0) for r in ledger["runs"]), 2)


def run_claude_legacy(env, work, budget, timeout, spent, monthly_cap, provider):
    """Legacy headless Claude Code runner retained for optional fallback."""
    cmd = [
        "claude", "-p", build_prompt(),
        "--model", os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        "--permission-mode", "bypassPermissions",
        "--output-format", "stream-json", "--verbose",
        "--max-budget-usd", budget,
        "--no-session-persistence",
    ]
    transcript = Path("/tmp") / f"{EXECUTION}.jsonl"
    started = time.time()
    env["RUN_DEADLINE_UTC"] = datetime.datetime.fromtimestamp(started + timeout, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    per_message, result, stopped = {}, None, {"why": None}
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    def stop():
        stopped["why"] = f"time limit ({timeout}s)"
        proc.send_signal(signal.SIGINT)
        time.sleep(20)
        if proc.poll() is None:
            proc.kill()

    timer = threading.Timer(timeout, stop)
    timer.start()
    with transcript.open("w") as out:
        for line in proc.stdout:
            out.write(line)
            try:
                event = json.loads(line)
            except ValueError:
                log("INFO", "claude output", text=line.strip()[:500])
                continue
            kind = event.get("type")
            if kind == "assistant":
                msg = event.get("message", {})
                if msg.get("id") and msg.get("usage"):
                    per_message[msg["id"]] = (msg.get("model", "?"), msg["usage"])
                for block in msg.get("content", []):
                    if block.get("type") == "tool_use":
                        name, detail = describe_tool(block)
                        log("INFO", f"tool {name}", tool=name, detail=detail,
                            subagent=bool(event.get("parent_tool_use_id")))
            elif kind == "result":
                result = event
    proc.wait()
    timer.cancel()

    minutes = round((time.time() - started) / 60, 1)
    saved = upload(transcript, transcript.name)
    cost = result.get("total_cost_usd") if result and result.get("total_cost_usd") is not None else float(budget)
    record_spend({"execution": EXECUTION, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                  "cost_usd": round(float(cost), 4), "estimated": not result})
    if result:
        ok = not result.get("is_error") and proc.returncode == 0
        log("INFO" if ok else "ERROR", "research run finished" if ok else "research run ended with an error",
            outcome=result.get("subtype"), minutes=minutes, turns=result.get("num_turns"),
            cost_usd_estimate=result.get("total_cost_usd"), month_to_date_usd=round(spent + float(cost), 2),
            model_usage=result.get("modelUsage"),
            final_note=str(result.get("result", ""))[:1000], transcript=saved)
        return 0 if ok else 1
    log("ERROR", "research run stopped before Claude finished", reason=stopped["why"] or f"claude exited {proc.returncode}",
        minutes=minutes, model_usage=summarise_usage(per_message), booked_usd=float(budget), transcript=saved)
    return 1


def main():
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        log("ERROR", "GITHUB_TOKEN is empty: add a version to the github-token secret")
        return 2
    env = {**os.environ, "GITHUB_TOKEN": token, "GH_TOKEN": token}
    provider = os.environ.get("MODEL_PROVIDER", "vertex_gemini")
    if provider == "anthropic":
        if not env.get("ANTHROPIC_API_KEY", "").strip():
            log("ERROR", "MODEL_PROVIDER is anthropic but ANTHROPIC_API_KEY is empty: add a version to the anthropic-api-key secret")
            return 2
        env["ANTHROPIC_API_KEY"] = env["ANTHROPIC_API_KEY"].strip()
        for name in ("CLAUDE_CODE_USE_VERTEX", "CLOUD_ML_REGION", "ANTHROPIC_VERTEX_PROJECT_ID"):
            env.pop(name, None)
    else:
        env.pop("ANTHROPIC_API_KEY", None)

    dry_run = os.environ.get("DRY_RUN") == "1"
    if not dry_run:
        sh("gh", "auth", "setup-git", env=env)
        sh("git", "config", "--global", "user.name", "Atlas Runner")
        sh("git", "config", "--global", "user.email", "noreply@johnbojanski.com")
        if not WORK.exists():
            sh("git", "clone", "--quiet", f"https://github.com/{REPO}.git", str(WORK), env=env)
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WORK, capture_output=True, text=True).stdout.strip()
    else:
        head = "dry-run"

    budget = os.environ.get("MAX_BUDGET_USD", "4")
    monthly_cap = float(os.environ.get("MONTHLY_CAP_USD", "15"))
    timeout = int(os.environ.get("RUN_TIMEOUT_SECONDS", "2700"))
    spent = 0.0
    if not dry_run:
        if not os.environ.get("SOURCE_CACHE_BUCKET"):
            log("ERROR", "SOURCE_CACHE_BUCKET is not set, so the monthly cap can't be checked; not running")
            return 2
        spent = month_to_date(read_ledger()[0])
        if spent + float(budget) > monthly_cap:
            log("ERROR", "monthly cap reached: not starting a research run", month=month_key(),
                month_to_date_usd=spent, run_cap_usd=float(budget), monthly_cap_usd=monthly_cap)
            return 0

    log("INFO", "research run starting", repo=REPO, main_head=head, budget_usd=float(budget),
        month_to_date_usd=spent, monthly_cap_usd=monthly_cap, provider=provider,
        vertex_region=env.get("CLOUD_ML_REGION") if provider.startswith("vertex") else None)
    if dry_run:
        log("INFO", "dry run: skipping model execution", provider=provider,
            triage_model=os.environ.get("GEMINI_TRIAGE_MODEL", "gemini-3.1-flash-lite"),
            draft_model=os.environ.get("GEMINI_DRAFT_MODEL", "gemini-3.8-flash"),
            review_model=os.environ.get("GEMINI_REVIEW_MODEL", "gemini-3.1-pro-preview"))
        return 0

    if provider == "vertex_gemini":
        import gemini_runner

        started = time.time()
        preferred = re.findall(r"\b[A-Z]{3}\b", os.environ.get("PREFERRED_COUNTRIES", "").upper())
        res = asyncio.run(gemini_runner.run_pipeline(
            work=WORK, log_fn=log, preferred_countries=preferred,
            budget_usd=float(budget), monthly_cap=monthly_cap, mtd_spent=spent,
            deadline_ts=started + timeout - 300,
        ))
        cost = float(res.get("cost_usd", 0.0))
        record_spend({"execution": EXECUTION, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                      "cost_usd": round(cost, 4), "estimated": True, "provider": "vertex_gemini"})
        log("INFO", "research run finished", minutes=round((time.time() - started) / 60, 1),
            cost_usd_estimate=cost, month_to_date_usd=round(spent + cost, 2),
            model_usage=res.get("model_usage"), final_note=res.get("note"))
        return 0

    return run_claude_legacy(env, WORK, budget, timeout, spent, monthly_cap, provider)


if __name__ == "__main__":
    sys.exit(main())
