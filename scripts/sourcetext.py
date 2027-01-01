"""Fetch, normalize and fingerprint source documents.

The repo never stores text copied from sources. Instead, a claim stores:
  - char_start / char_end: offsets into the *normalized* source text
  - passage_sha256: SHA-256 of that normalized passage

Anyone can re-fetch the source, normalize it the same way, and confirm the
passage is still there and unchanged. Cached source text lives in .cache/
(gitignored) and is never committed.

CLI:
  python scripts/sourcetext.py fetch <source_id> <url>
  python scripts/sourcetext.py cache <source_id> <local file>   (an official copy John attached)
  python scripts/sourcetext.py index <source_id>                (build local FTS5 passage index)
  python scripts/sourcetext.py search <source_id> <query> [--limit 5]
  python scripts/sourcetext.py locate <source_id> < passage.txt
      -> prints {"char_start": .., "char_end": .., "passage_sha256": ".."}
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import unicodedata
from urllib.parse import urlparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "sources"

USER_AGENT = "GlobalHealthcareAtlas/0.1 (research; john@johnbojanski.com; +https://github.com/MSAltaman/globalhealthcare)"

_REPLACEMENTS = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'",
    "“": '"', "”": '"', "„": '"',
    "–": "-", "—": "-", "−": "-",
    " ": " ", "­": "",  # nbsp, soft hyphen
}


def normalize(text: str) -> str:
    """Make text comparable across HTML/PDF extraction quirks.

    NFKC (splits ligatures like 'ﬁ'), straightens quotes and dashes, joins
    words hyphenated across line breaks, and collapses all whitespace runs to
    a single space. Case is preserved.
    """
    text = unicodedata.normalize("NFKC", text)
    for a, b in _REPLACEMENTS.items():
        text = text.replace(a, b)
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def extract_text(content: bytes, content_type: str, url: str) -> str:
    ct = (content_type or "").lower()
    if "pdf" in ct or url.lower().endswith(".pdf") or content[:5] == b"%PDF-":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        # Page markers let locators cite pages; they are part of normalized text.
        parts = [f"[[page {i}]] {p.extract_text() or ''}" for i, p in enumerate(reader.pages, start=1)]
        return "\n".join(parts)
    import warnings

    from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

    warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form"]):
        tag.decompose()
    return soup.get_text(" ")


def cache_path(source_id: str) -> Path:
    return CACHE / f"{source_id}.txt"


def extractor_id(content: bytes, content_type: str, url: str) -> str:
    """Name and version of the library that turns this document into text.

    Claims record it when anchored (locator.extracted_with), so a passage that
    stops matching can be told apart from a source that really changed: a
    different pypdf or beautifulsoup4 version extracts slightly different text.
    """
    from importlib.metadata import version

    ct = (content_type or "").lower()
    if "pdf" in ct or url.lower().endswith(".pdf") or content[:5] == b"%PDF-":
        return f"pypdf {version('pypdf')}"
    return f"beautifulsoup4 {version('beautifulsoup4')}"


def _write_cache(source_id: str, text: str, extractor: str) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_path(source_id).write_text(text, encoding="utf-8")
    (CACHE / f"{source_id}.meta.json").write_text(json.dumps({"extracted_with": extractor}), encoding="utf-8")
    try:
        index_source(source_id, text)
    except sqlite3.OperationalError:
        pass


def _index_path() -> Path:
    return CACHE / "index.sqlite"


def _connect_index() -> sqlite3.Connection:
    CACHE.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(_index_path())
    con.execute(
        "CREATE TABLE IF NOT EXISTS passages ("
        "source_id TEXT NOT NULL, chunk_idx INTEGER NOT NULL, "
        "char_start INTEGER NOT NULL, char_end INTEGER NOT NULL, "
        "page INTEGER, text TEXT NOT NULL, "
        "PRIMARY KEY (source_id, chunk_idx))"
    )
    con.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5("
        "source_id UNINDEXED, chunk_idx UNINDEXED, text, tokenize='unicode61')"
    )
    return con


def _chunk_text(text: str, max_chars: int = 900, stride: int = 650) -> list[tuple[int, int, int | None, str]]:
    """Split normalized text into overlapping word-aligned chunks without crossing page markers."""
    n = len(text)
    if n == 0:
        return []
    page_markers = [(m.start(), int(m.group(1))) for m in re.finditer(r"\[\[page (\d+)\]\]", text)]
    p_idx = 0
    chunks: list[tuple[int, int, int | None, str]] = []
    pos = 0
    while pos < n:
        while p_idx + 1 < len(page_markers) and page_markers[p_idx + 1][0] <= pos:
            p_idx += 1
        next_page_pos = page_markers[p_idx + 1][0] if p_idx + 1 < len(page_markers) else n
        end = min(n, pos + max_chars, next_page_pos)
        if end < n and end < next_page_pos:
            ws = text.rfind(" ", pos + (end - pos) // 2, end)
            if ws > pos:
                end = ws
        page = page_markers[p_idx][1] if page_markers and page_markers[p_idx][0] <= pos else None
        chunks.append((pos, end, page, text[pos:end]))
        if end >= n:
            break
        if end == next_page_pos:
            pos = next_page_pos
            continue
        next_pos = pos + stride
        if next_pos < n and next_pos < next_page_pos:
            ws = text.find(" ", next_pos)
            if 0 <= ws < end:
                next_pos = ws + 1
        pos = max(pos + 1, min(next_pos, next_page_pos))
    return chunks


def index_source(source_id: str, text: str | None = None) -> int:
    """Index a cached source into SQLite FTS5 for 0-token passage lookup."""
    if text is None:
        text = load(source_id)
        if text is None:
            raise FileNotFoundError(f"No cached text for {source_id}; run fetch first.")
    chunks = _chunk_text(text)
    with _connect_index() as con:
        con.execute("DELETE FROM passages_fts WHERE source_id = ?", (source_id,))
        con.execute("DELETE FROM passages WHERE source_id = ?", (source_id,))
        con.executemany(
            "INSERT INTO passages (source_id, chunk_idx, char_start, char_end, page, text) VALUES (?, ?, ?, ?, ?, ?)",
            [(source_id, i, cs, ce, pg, txt) for i, (cs, ce, pg, txt) in enumerate(chunks)],
        )
        con.executemany(
            "INSERT INTO passages_fts (source_id, chunk_idx, text) VALUES (?, ?, ?)",
            [(source_id, i, txt) for i, (_, _, _, txt) in enumerate(chunks)],
        )
    return len(chunks)


def search(source_id: str, query: str, limit: int = 5) -> list[dict]:
    """Return top matching passages with exact character offsets from the local FTS5 index."""
    with _connect_index() as con:
        has_rows = con.execute("SELECT 1 FROM passages WHERE source_id = ? LIMIT 1", (source_id,)).fetchone()
    if not has_rows:
        if load(source_id) is None:
            raise FileNotFoundError(f"No cached text for {source_id}; run fetch first.")
        index_source(source_id)

    tokens = list(dict.fromkeys(re.findall(r"[A-Za-z0-9]{2,}", query)))[:16]
    with _connect_index() as con:
        if not tokens:
            rows = con.execute(
                "SELECT page, char_start, char_end, text, 0.0 FROM passages "
                "WHERE source_id = ? ORDER BY chunk_idx LIMIT ?",
                (source_id, limit),
            ).fetchall()
        else:
            fts_query = " OR ".join(f'"{t}"' for t in tokens)
            rows = con.execute(
                "SELECT p.page, p.char_start, p.char_end, p.text, bm25(passages_fts) AS rank "
                "FROM passages_fts f "
                "JOIN passages p ON p.source_id = f.source_id AND p.chunk_idx = f.chunk_idx "
                "WHERE f.source_id = ? AND passages_fts MATCH ? "
                "ORDER BY rank LIMIT ?",
                (source_id, fts_query, limit),
            ).fetchall()
    return [
        {"source_id": source_id, "page": pg, "char_start": cs, "char_end": ce,
         "snippet": txt, "score": round(-float(rank), 4)}
        for pg, cs, ce, txt, rank in rows
    ]


def extracted_with(source_id: str) -> str | None:
    """The extractor recorded when this source's cached text was made, if known."""
    p = CACHE / f"{source_id}.meta.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("extracted_with")
    except (OSError, ValueError):
        return None


def cache_file(source_id: str, path: str) -> str:
    """Cache a source from a local file (an official copy attached by John when
    the site refuses automated downloads). Returns normalized text."""
    content = Path(path).read_bytes()
    text = normalize(extract_text(content, "", path))
    _write_cache(source_id, text, extractor_id(content, "", path))
    return text


def _fetch_from_gcs_manual(source_id: str) -> tuple[bytes, str, str] | None:
    """Check GCS manual/ drop folder for official PDFs uploaded by browser when sites block scripts."""
    bucket = os.environ.get("SOURCE_CACHE_BUCKET", "").strip()
    if not bucket:
        return None
    try:
        from google.cloud import storage
    except ImportError:
        return None
    b = storage.Client().bucket(bucket)
    for ext, ct in ((".pdf", "application/pdf"), (".txt", "text/plain"), (".html", "text/html")):
        blob = b.blob(f"manual/{source_id}{ext}")
        if blob.exists():
            return blob.download_as_bytes(), ct, f"{source_id}{ext}"
    return None


def _looks_blocked_html(content: bytes, content_type: str) -> bool:
    if "html" not in (content_type or "").lower() and content[:5] == b"%PDF-":
        return False
    if len(content) > 12_000:
        return False
    low = content.decode("utf-8", errors="ignore").lower()
    return any(m in low for m in ("just a moment...", "cf-browser-verification", "attention required!", "cf-turnstile", "enable javascript and cookies"))


def _has_captcha_gate(content: bytes) -> bool:
    low = content[:30_000].decode("utf-8", errors="ignore").lower()
    return any(m in low for m in ("cf-turnstile", "g-recaptcha", "hcaptcha", "verify you are human"))


def _fetch_with_playwright(url: str, timeout: int = 60) -> tuple[bytes, str] | None:
    """Fallback for public non-CAPTCHA pages/PDFs that reject bare script User-Agents."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            ctx = browser.new_context()
            page = ctx.new_page()
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            if resp is None:
                return None
            ct = resp.headers.get("content-type", "")
            body = resp.body() if ("pdf" in ct.lower() or url.lower().endswith(".pdf")) else page.content().encode("utf-8")
            if _has_captcha_gate(body):
                raise PermissionError(f"CAPTCHA/anti-bot gate on {url}; upload official PDF to GCS manual/ instead.")
            if resp.status >= 400:
                return None
            return body, ct
        finally:
            browser.close()


def fetch(source_id: str, url: str, timeout: int = 60) -> str:
    """Download a source (or load from GCS manual/), normalize it, cache and index it."""
    import requests

    manual = _fetch_from_gcs_manual(source_id)
    if manual is not None:
        content, ct, name = manual
        text = normalize(extract_text(content, ct, name))
        _write_cache(source_id, text, extractor_id(content, ct, name))
        return text

    content: bytes | None = None
    ct = ""
    tried_pw = False
    try:
        host = urlparse(url).netloc.lower()
        if host == "sec.gov" or host.endswith(".sec.gov"):
            headers = {"User-Agent": "GlobalHealthcareAtlas john@johnbojanski.com"}
        else:
            headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,application/pdf,*/*"}
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code in (403, 429) or _looks_blocked_html(resp.content, resp.headers.get("content-type", "")):
            tried_pw = True
            fb = _fetch_with_playwright(url, timeout=timeout)
            if fb is not None:
                content, ct = fb
            else:
                resp.raise_for_status()
        else:
            resp.raise_for_status()
            content, ct = resp.content, resp.headers.get("content-type", "")
    except requests.HTTPError:
        if tried_pw:
            raise
        fb = _fetch_with_playwright(url, timeout=timeout)
        if fb is None:
            raise
        content, ct = fb

    text = normalize(extract_text(content, ct, url))
    _write_cache(source_id, text, extractor_id(content, ct, url))
    return text


def load(source_id: str) -> str | None:
    p = cache_path(source_id)
    return p.read_text(encoding="utf-8") if p.exists() else None


def locate(source_text: str, passage: str) -> dict:
    """Find a passage in normalized source text and fingerprint it.

    Raises ValueError if the passage is absent or ambiguous, so a claim can
    never be anchored to text the source does not contain.
    """
    needle = normalize(passage)
    if len(needle) < 20:
        raise ValueError("Passage too short to anchor reliably (min 20 characters).")
    start = source_text.find(needle)
    if start < 0:
        raise ValueError("Passage not found in source text.")
    if source_text.find(needle, start + 1) >= 0:
        raise ValueError("Passage occurs more than once; extend it so it is unique.")
    end = start + len(needle)
    head = needle[:HEAD_LEN]
    return {"char_start": start, "char_end": end, "passage_sha256": sha256(needle),
            "head_sha256": sha256(head), "head_len": len(head)}


HEAD_LEN = 32  # characters fingerprinted separately to find a passage again
NEAR = 50_000  # how far around the old offset to search for claims without a head fingerprint
_head_index: dict[tuple[int, int], dict[str, list[int]]] = {}


def relocate(source_text: str, length: int, passage_sha256: str,
             head_sha256: str | None = None, head_len: int | None = None, near: int | None = None) -> int | None:
    """New start offset of an unchanged passage whose position moved, or None.

    Download and extraction can shift a source's text by a few characters
    between runs (a changed header, a page number), so offsets alone are
    fragile. With a head fingerprint, every window of head_len characters is
    hashed once per text and candidates are confirmed with the full
    fingerprint. Older anchors without one are searched for within NEAR
    characters of their old offset. Only the exact passage is accepted, so a
    changed passage still fails.
    """
    def confirm(start: int) -> bool:
        return start + length <= len(source_text) and sha256(source_text[start:start + length]) == passage_sha256

    if head_sha256 and head_len:
        key = (id(source_text), head_len)
        index = _head_index.get(key)
        if index is None:
            index = {}
            for i in range(len(source_text) - head_len + 1):
                index.setdefault(sha256(source_text[i:i + head_len]), []).append(i)
            _head_index[key] = index
        found = [s for s in index.get(head_sha256, []) if confirm(s)]
        return found[0] if len(found) == 1 else None
    if near is None:
        return None
    lo, hi = max(0, near - NEAR), min(len(source_text) - length, near + NEAR)
    found = [s for s in range(lo, hi + 1) if confirm(s)]
    return found[0] if len(found) == 1 else None


def check(source_text: str, char_start: int, char_end: int, passage_sha256: str) -> bool:
    """True if the fingerprinted passage is present, unchanged, at its offsets."""
    if char_end > len(source_text) or char_start >= char_end:
        return False
    return sha256(source_text[char_start:char_end]) == passage_sha256


def _main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "fetch":
        text = fetch(argv[1], argv[2])
        print(json.dumps({"source_id": argv[1], "chars": len(text), "content_sha256": sha256(text)}))
        return 0
    if len(argv) == 3 and argv[0] == "cache":
        text = cache_file(argv[1], argv[2])
        print(json.dumps({"source_id": argv[1], "chars": len(text), "content_sha256": sha256(text),
                          "extracted_with": extracted_with(argv[1])}))
        return 0
    if len(argv) == 2 and argv[0] == "index":
        count = index_source(argv[1])
        print(json.dumps({"source_id": argv[1], "chunks": count}))
        return 0
    if len(argv) >= 3 and argv[0] == "search":
        limit = 5
        if "--limit" in argv:
            idx = argv.index("--limit")
            limit = int(argv[idx + 1])
            q_parts = [a for i, a in enumerate(argv[2:], 2) if i not in (idx, idx + 1)]
        else:
            q_parts = argv[2:]
        print(json.dumps(search(argv[1], " ".join(q_parts), limit=limit), indent=2, ensure_ascii=False))
        return 0
    if len(argv) == 2 and argv[0] == "locate":
        text = load(argv[1])
        if text is None:
            print(f"No cached text for {argv[1]}; run fetch first.", file=sys.stderr)
            return 2
        try:
            print(json.dumps(locate(text, sys.stdin.read())))
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 1
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
