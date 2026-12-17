"""Command bar search: instant catalog and reference results, then keyword and semantic hits from the index service."""

import re

from core.docs import catalog
from core.docs.parsing import read_md
from core.index.corpus import split_h2_sections, strip_metadata_block
from core.reference import sheets
from core.search import jump
from core.service import client

import config

MAX_QUERY_CHARS = 200
DOC_LIMIT = 8
REFERENCE_LIMIT = 4
SNIPPET_CHARS = 110
SERVICE_TIMEOUT = 4.0
SEMANTIC_TIMEOUT = 8.0
SERVICE_ERRORS = (OSError, ValueError, client.ServiceError)


def terms_of(query: str) -> list[str]:
    return [t for t in re.split(r"\s+", (query or "").lower().strip()) if t][:8]


def snippet_around(text: str, terms: list[str]) -> str:
    """About one line of text around the first query word found in it."""
    flat = re.sub(r"\s+", " ", text or "").strip()
    low = flat.lower()
    found = [low.find(t) for t in terms if t in low]
    start = max(0, (min(found) if found else 0) - 40)
    out = flat[start:start + SNIPPET_CHARS]
    return ("..." if start else "") + out + ("..." if start + SNIPPET_CHARS < len(flat) else "")


def _best_section(path: str, terms: list[str]) -> tuple[str, str]:
    """The H2 section of a document that best matches the words, with a snippet from it."""
    try:
        body = strip_metadata_block(read_md(config.WORKSPACE_ROOT / path, warn=False))
    except OSError:
        return "", ""
    best, best_score = ("", ""), 0
    for heading, text in split_h2_sections(body):
        if not heading:
            continue
        score = sum(4 * (t in heading.lower()) + min(text.lower().count(t), 3) for t in terms)
        if score > best_score:
            best, best_score = (heading, snippet_around(text, terms)), score
    return best


def catalog_hits(query: str, limit: int = DOC_LIMIT) -> list[dict]:
    """Catalog documents holding every word in title, description, snippet, tags, ID or path."""
    terms = terms_of(query)
    scored = []
    for entry in catalog.all_entries():
        if entry.get("type") == "template":
            continue
        title = (entry.get("title") or "").lower()
        hay = " ".join([title, (entry.get("description") or "").lower(), (entry.get("snippet") or "").lower(),
                        " ".join(entry.get("tags") or []), (entry.get("work_id") or "").lower(), entry["path"].lower()])
        if terms and all(t in hay for t in terms):
            score = sum(3 * (t in title) + 2 * (t in (entry.get("description") or "").lower()) + 1 for t in terms)
            scored.append((score, entry.get("updated") or entry.get("created") or "", entry["path"]))
    scored.sort(key=lambda r: r[1], reverse=True)
    scored.sort(key=lambda r: -r[0])
    hits = []
    for score, _, path in scored[:limit]:
        section, snippet = _best_section(path, terms)
        hits.append({"path": path, "section": section, "snippet": snippet, "score": score})
    return hits


def local_results(query) -> dict:
    """Everything that needs no service: exact jumps, catalog matches and reference entries."""
    query = query.strip() if isinstance(query, str) else ""
    if not query or len(query) > MAX_QUERY_CHARS:
        return {"jump": [], "docs": [], "reference": []}
    return {"jump": jump.resolve(query), "docs": catalog_hits(query),
            "reference": sheets.find(query, REFERENCE_LIMIT)}


def _shape(raw_hits: list, terms: list[str], limit: int) -> list[dict]:
    """Service hits limited to catalog documents, one per path, with a snippet and the matched H2 section."""
    out, seen = [], set()
    for hit in raw_hits:
        path = hit.get("path")
        if not isinstance(path, str) or path in seen or not catalog.entry_for(path):
            continue
        seen.add(path)
        out.append({"path": path, "section": hit.get("section") or "",
                    "snippet": snippet_around(hit.get("content") or "", terms), "score": hit.get("score", 0)})
    return out[:limit]


def _query_ok(query) -> str:
    return query.strip() if isinstance(query, str) and 0 < len(query.strip()) <= MAX_QUERY_CHARS else ""


def keyword_hits(query, limit: int = DOC_LIMIT) -> dict:
    """Keyword matches from the index service, which answers them while its models load."""
    query = _query_ok(query)
    if not query:
        return {"mode": "none", "hits": []}
    try:
        found = client.keyword(query, top_k=limit * 2, timeout=SERVICE_TIMEOUT)
    except SERVICE_ERRORS:
        return {"mode": "offline", "hits": []}
    return {"mode": "keyword", "hits": _shape(found.get("hits", []), terms_of(query), limit)}


def semantic_hits(query, limit: int = DOC_LIMIT) -> dict:
    """Semantic matches once the service reports semantic mode; otherwise no hits and the service state."""
    query = _query_ok(query)
    if not query:
        return {"mode": "none", "state": "", "hits": []}
    try:
        found = client.search(query, top_k=limit * 2, timeout=SEMANTIC_TIMEOUT)
    except SERVICE_ERRORS:
        return {"mode": "offline", "state": "offline", "hits": []}
    mode = found.get("mode", "keyword")
    hits = _shape(found.get("hits", []), terms_of(query), limit) if mode == "semantic" else []
    return {"mode": mode, "state": found.get("state", ""), "hits": hits}
