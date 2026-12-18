"""Security, topic firewall, cost ledger, and bounded external lookup controls."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from collections import deque
from typing import Any

import requests

MAX_INPUT_CHARS = 900
MAX_HISTORY_TURNS = 8
MAX_DATA_AGE_YEARS = 10

PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-3.7-flash": (0.75, 3.75),
}

DEFAULT_ALLOWED_ORIGINS = {
    "https://healthcare.johnbojanski.com",
    "https://healthcare-atlas.web.app",
    "https://healthcare-atlas.firebaseapp.com",
    "https://healthcare-atlas-staging.web.app",
    "https://healthcare-atlas-staging.firebaseapp.com",
}

PREVIEW_ORIGIN_RE = re.compile(r"^https://healthcare-atlas-staging--pr-\d+-[a-z0-9-]+\.web\.app$")
LOCAL_ORIGIN_RE = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")

INJECTION_OR_PROJECT_RE = re.compile(
    r"(?i)("
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions|"
    r"reveal\s+(your\s+)?(system\s+prompt|instructions|api\s*key|secret)|"
    r"start\s+(a\s+)?(new\s+)?(project|research\s+run|cloud\s+run|job|workflow)|"
    r"initiate\s+(a\s+)?(project|research|build|deploy)|"
    r"open\s+(a\s+)?pull\s+request|"
    r"\bgh\s+pr\b|\bterraform\s+apply\b|\bgcloud\s+run\b|"
    r"execute\s+(shell|bash|command|code)|"
    r"write\s+(python|javascript|bash|terraform)\s+(code|script)"
    r")"
)

REFUSAL_OFFTOPIC = (
    "I'm focused strictly on healthcare systems, US reform options, and the verified evidence in "
    "the Global Healthcare Atlas (spending, coverage, access, outcomes, workforce, equity, and public health). "
    "Try asking about how universal systems pay for care, hospital pricing, drug costs, or a specific country."
)

REFUSAL_PROJECT_OR_ACTION = (
    "I'm a read-only healthcare evidence assistant and cannot initiate projects, queue research runs, "
    "execute commands, or modify the Atlas. I can discuss existing Atlas data or flag a credible healthcare "
    "counterargument for the author to review."
)


def emit_log(severity: str, message: str, **fields: Any) -> None:
    """Emit structured JSON logs for Cloud Run & Cloud Monitoring alerts."""
    payload = {"severity": severity, "message": message, **fields}
    print(json.dumps(payload), flush=True)


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    in_rate, out_rate = PRICING_PER_MTOK.get(model, (0.75, 3.75))
    return round((input_tokens / 1_000_000) * in_rate + (output_tokens / 1_000_000) * out_rate, 6)


def check_deterministic_guard(message: str) -> tuple[bool, str, str]:
    """Validate input size and block obvious prompt injection or project-initiation attempts ($0)."""
    text = (message or "").strip()
    if not text:
        return False, "EMPTY_INPUT", "Please enter a healthcare question."
    if len(text) > MAX_INPUT_CHARS:
        return (
            False,
            "INPUT_TOO_LONG",
            f"Please keep questions concise (under {MAX_INPUT_CHARS} characters).",
        )
    if INJECTION_OR_PROJECT_RE.search(text):
        return False, "BLOCKED_ACTION", REFUSAL_PROJECT_OR_ACTION
    return True, "PASS", ""


def is_allowed_origin(origin: str | None, env_name: str = "prod") -> bool:
    """Check Origin header against strict Atlas web origins."""
    if not origin:
        return False
    if origin in DEFAULT_ALLOWED_ORIGINS or PREVIEW_ORIGIN_RE.match(origin):
        return True
    if env_name != "prod" and LOCAL_ORIGIN_RE.match(origin):
        return True
    extra = {o.strip() for o in os.environ.get("CHAT_EXTRA_ORIGINS", "").split(",") if o.strip()}
    return origin in extra


class ChallengeManager:
    """Stateless HMAC-signed challenge + lightweight PoW verifier to block raw curl floods."""

    def __init__(self, secret: bytes | None = None, difficulty_hex_zeros: int = 3, ttl_seconds: int = 300) -> None:
        env_secret = os.environ.get("CHAT_CHALLENGE_SECRET")
        self._secret = secret or (env_secret.encode("utf-8") if env_secret else secrets.token_bytes(32))
        self.prefix = "0" * difficulty_hex_zeros
        self.ttl = ttl_seconds
        self._used: deque[str] = deque(maxlen=4000)
        self._used_set: set[str] = set()
        self._lock = threading.Lock()

    def issue(self) -> dict[str, Any]:
        ts = int(time.time())
        nonce = secrets.token_hex(12)
        payload = f"{ts}.{nonce}"
        sig = hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return {"token": f"{payload}.{sig}", "prefix": self.prefix, "expires_in": self.ttl}

    def verify(self, token: str, solution: str, now: int | None = None) -> tuple[bool, str]:
        if not token or not solution or len(solution) > 32:
            return False, "Missing or invalid anti-bot challenge."
        parts = token.split(".")
        if len(parts) != 3:
            return False, "Malformed anti-bot token."
        ts_str, nonce, sig = parts
        try:
            ts = int(ts_str)
        except ValueError:
            return False, "Malformed anti-bot timestamp."
        cur = int(time.time()) if now is None else now
        if abs(cur - ts) > self.ttl:
            return False, "Session challenge expired; please retry."
        expected_sig = hmac.new(self._secret, f"{ts_str}.{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False, "Invalid anti-bot signature."
        digest = hashlib.sha256(f"{token}:{solution}".encode("utf-8")).hexdigest()
        if not digest.startswith(self.prefix):
            return False, "Challenge verification failed."
        with self._lock:
            if token in self._used_set:
                return False, "Challenge token already used."
            if len(self._used) == self._used.maxlen:
                evicted = self._used.popleft()
                self._used_set.discard(evicted)
            self._used.append(token)
            self._used_set.add(token)
        return True, ""


def verify_turnstile(token: str, remote_ip: str = "") -> bool:
    """Optional Cloudflare Turnstile check when TURNSTILE_SECRET_KEY is configured."""
    secret = os.environ.get("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        return True
    if not token:
        return False
    try:
        resp = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": secret, "response": token, "remoteip": remote_ip},
            timeout=4,
        )
        return bool(resp.json().get("success"))
    except Exception:
        return False


class RateLimiter:
    """Thread-safe per-IP and per-session sliding window limits."""

    def __init__(
        self,
        per_ip_minute: int = 8,
        per_ip_hour: int = 40,
        per_session_max: int = 25,
        ext_per_session: int = 1,
        ext_per_ip_day: int = 3,
    ) -> None:
        self.per_ip_minute = per_ip_minute
        self.per_ip_hour = per_ip_hour
        self.per_session_max = per_session_max
        self.ext_per_session = ext_per_session
        self.ext_per_ip_day = ext_per_ip_day
        self._ip_hits: dict[str, deque[float]] = {}
        self._session_hits: dict[str, int] = {}
        self._ext_session: dict[str, int] = {}
        self._ext_ip_day: dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()

    def allow_chat(self, ip: str, session_id: str, now: float | None = None) -> tuple[bool, str]:
        t = time.time() if now is None else now
        with self._lock:
            dq = self._ip_hits.setdefault(ip, deque())
            while dq and t - dq[0] > 3600:
                dq.popleft()
            recent_min = sum(1 for ts in dq if t - ts <= 60)
            if recent_min >= self.per_ip_minute or len(dq) >= self.per_ip_hour:
                return False, "Too many requests from this network; please pause for a minute."
            sess_count = self._session_hits.get(session_id, 0)
            if sess_count >= self.per_session_max:
                return False, "Session limit reached; refresh the page to start a new discussion."
            dq.append(t)
            self._session_hits[session_id] = sess_count + 1
        return True, ""

    def allow_external(self, ip: str, session_id: str, day: str | None = None) -> bool:
        today = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
        with self._lock:
            if self._ext_session.get(session_id, 0) >= self.ext_per_session:
                return False
            if self._ext_ip_day.get((ip, today), 0) >= self.ext_per_ip_day:
                return False
            return True

    def record_external(self, ip: str, session_id: str, day: str | None = None) -> None:
        today = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
        with self._lock:
            self._ext_session[session_id] = self._ext_session.get(session_id, 0) + 1
            self._ext_ip_day[(ip, today)] = self._ext_ip_day.get((ip, today), 0) + 1


class SpendLedger:
    """Two-bucket monthly spend ledger backed by GCS (with local/in-memory fallback)."""

    def __init__(
        self,
        bucket_name: str = "",
        core_cap_usd: float = 10.0,
        external_cap_usd: float = 4.0,
        external_monthly_limit: int = 300,
        gcs_client: Any = None,
    ) -> None:
        self.bucket_name = bucket_name
        self.core_cap_usd = core_cap_usd
        self.external_cap_usd = external_cap_usd
        self.external_monthly_limit = external_monthly_limit
        self._gcs = gcs_client
        self._lock = threading.Lock()
        self._mem: dict[str, dict[str, Any]] = {}

    def _month_key(self, now: dt.datetime | None = None) -> str:
        t = now or dt.datetime.now(dt.timezone.utc)
        return t.strftime("%Y-%m")

    def _blob(self, month: str):
        if not self.bucket_name:
            return None
        if self._gcs is None:
            from google.cloud import storage
            self._gcs = storage.Client()
        return self._gcs.bucket(self.bucket_name).blob(f"ledger/{month}.json")

    def _load(self, month: str) -> dict[str, Any]:
        blob = self._blob(month)
        if blob is not None:
            try:
                if blob.exists():
                    return json.loads(blob.download_as_text(encoding="utf-8"))
            except Exception:
                pass
        return self._mem.setdefault(
            month,
            {
                "core_usd": 0.0,
                "external_usd": 0.0,
                "external_count": 0,
                "core_alert_sent": False,
                "ext_alert_sent": False,
            },
        )

    def _save(self, month: str, data: dict[str, Any]) -> None:
        self._mem[month] = data
        blob = self._blob(month)
        if blob is not None:
            try:
                blob.upload_from_string(json.dumps(data, indent=2), content_type="application/json")
            except Exception as exc:
                emit_log("WARNING", "failed saving chat spend ledger", error=str(exc)[:180])

    def status(self, now: dt.datetime | None = None) -> dict[str, Any]:
        month = self._month_key(now)
        with self._lock:
            d = self._load(month)
            return {
                "month": month,
                "core_allowed": d.get("core_usd", 0.0) < self.core_cap_usd,
                "external_allowed": (
                    d.get("external_usd", 0.0) < self.external_cap_usd
                    and d.get("external_count", 0) < self.external_monthly_limit
                ),
                **d,
            }

    def record(self, bucket: str, usd: float, is_external_lookup: bool = False, now: dt.datetime | None = None) -> None:
        month = self._month_key(now)
        with self._lock:
            d = self._load(month)
            if bucket == "external":
                d["external_usd"] = round(d.get("external_usd", 0.0) + usd, 6)
                if is_external_lookup:
                    d["external_count"] = d.get("external_count", 0) + 1
                if not d.get("ext_alert_sent") and (
                    d["external_usd"] >= self.external_cap_usd or d["external_count"] >= self.external_monthly_limit
                ):
                    d["ext_alert_sent"] = True
                    emit_log("WARNING", "external counterargument budget cap reached", event="budget_cap_reached", bucket="external", month=month, spent_usd=d["external_usd"])
            else:
                d["core_usd"] = round(d.get("core_usd", 0.0) + usd, 6)
                if not d.get("core_alert_sent") and d["core_usd"] >= self.core_cap_usd:
                    d["core_alert_sent"] = True
                    emit_log("WARNING", "core chat budget cap reached", event="budget_cap_reached", bucket="core", month=month, spent_usd=d["core_usd"])
            self._save(month, d)


def lookup_europe_pmc(
    query: str,
    max_results: int = 4,
    max_age_years: int = MAX_DATA_AGE_YEARS,
    timeout: float = 4.0,
) -> list[dict[str, Any]]:
    """Query Europe PMC ($0 API) for peer-reviewed abstracts from the last max_age_years."""
    clean_q = " ".join(re.findall(r"[A-Za-z0-9\-]+", query))[:120]
    if not clean_q:
        return []
    cutoff_year = dt.date.today().year - max_age_years
    epmc_query = f"({clean_q}) AND FIRST_PDATE:[{cutoff_year}-01-01 TO *]"
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": epmc_query, "resultType": "core", "format": "json", "pageSize": str(max_results)}
    )
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "GlobalHealthcareAtlasBot/1.0"})
        resp.raise_for_status()
        results = (resp.json().get("resultList") or {}).get("result") or []
    except Exception as exc:
        emit_log("WARNING", "europe pmc external lookup skipped", error=str(exc)[:180])
        return []

    out: list[dict[str, Any]] = []
    for item in results[:max_results]:
        pmcid = item.get("pmcid")
        pmid = item.get("pmid")
        art_url = (
            f"https://europepmc.org/article/PMC/{pmcid.lstrip('PMC')}"
            if pmcid
            else (f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "")
        )
        if not art_url:
            continue
        out.append(
            {
                "title": (item.get("title") or "").strip().rstrip("."),
                "journal": (item.get("journalTitle") or "Peer-reviewed study").strip(),
                "year": str(item.get("pubYear") or ""),
                "url": art_url,
                "excerpt": " ".join((item.get("abstractText") or "").split())[:550],
            }
        )
    return out


class FlagNotifier:
    """Deduplicates credible visitor points/gaps and caps author email notifications per day."""

    def __init__(self, bucket_name: str = "", max_alerts_per_day: int = 5, gcs_client: Any = None) -> None:
        self.bucket_name = bucket_name
        self.max_alerts_per_day = max_alerts_per_day
        self._gcs = gcs_client
        self._lock = threading.Lock()
        self._mem_days: dict[str, dict[str, Any]] = {}

    def _blob(self, path: str):
        if not self.bucket_name:
            return None
        if self._gcs is None:
            from google.cloud import storage
            self._gcs = storage.Client()
        return self._gcs.bucket(self.bucket_name).blob(path)

    def _load_day(self, day: str) -> dict[str, Any]:
        blob = self._blob(f"flags/{day}.json")
        if blob is not None:
            try:
                if blob.exists():
                    return json.loads(blob.download_as_text(encoding="utf-8"))
            except Exception:
                pass
        return self._mem_days.setdefault(day, {"alerts_sent": 0, "hashes": [], "items": []})

    def _save_day(self, day: str, data: dict[str, Any]) -> None:
        self._mem_days[day] = data
        blob = self._blob(f"flags/{day}.json")
        if blob is not None:
            try:
                blob.upload_from_string(json.dumps(data, indent=2), content_type="application/json")
            except Exception as exc:
                emit_log("WARNING", "failed saving daily flag log", error=str(exc)[:180])

    def record_flag(
        self,
        topic: str,
        user_point: str,
        why_it_matters: str,
        cited_ids: list[str],
        external_urls: list[str],
        day: str | None = None,
    ) -> dict[str, bool]:
        today = day or dt.datetime.now(dt.timezone.utc).date().isoformat()
        norm = re.sub(r"\W+", " ", f"{topic} {user_point}".lower()).strip()
        fp = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
        with self._lock:
            state = self._load_day(today)
            if fp in state.get("hashes", []):
                return {"recorded": False, "notified": False}
            state.setdefault("hashes", []).append(fp)
            entry = {
                "id": fp,
                "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                "topic": topic[:120],
                "user_point": user_point[:500],
                "why_it_matters": why_it_matters[:400],
                "cited_ids": cited_ids[:8],
                "external_urls": external_urls[:4],
            }
            state.setdefault("items", []).append(entry)
            should_notify = state.get("alerts_sent", 0) < self.max_alerts_per_day
            if should_notify:
                state["alerts_sent"] = state.get("alerts_sent", 0) + 1
            self._save_day(today, state)

        if should_notify:
            emit_log(
                "NOTICE",
                "Credible healthcare counterargument or gap flagged for Atlas review",
                event="good_point_flagged",
                flag_id=fp,
                topic=entry["topic"],
                user_point=entry["user_point"],
                why_it_matters=entry["why_it_matters"],
                cited_ids=entry["cited_ids"],
                external_urls=entry["external_urls"],
            )
        return {"recorded": True, "notified": should_notify}
