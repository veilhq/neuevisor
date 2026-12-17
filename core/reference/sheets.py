"""Reference entries from the sheets folder, and a search over them for the command bar."""

import re

import config
from core.docs import catalog
from core.docs.parsing import read_md
from core.reference.parse import parse_sheet

MAX_QUERY_TERMS = 6
_cache: dict = {}


def sheet_entries() -> list[dict]:
    """Every entry of every sheet in the reference folder, with its section, sheet title and path."""
    out = []
    for doc in sorted(catalog.all_entries(), key=lambda e: e["path"]):
        name = doc["path"].rsplit("/", 1)[-1]
        if doc.get("directory") != config.REFERENCE_FOLDER or name.startswith("_"):
            continue
        out.extend(_parsed(doc, name))
    return out


def _parsed(doc: dict, name: str) -> list[dict]:
    """One sheet's entries, reparsed only when its file time changes."""
    full = config.WORKSPACE_ROOT / doc["path"]
    try:
        stamp = full.stat().st_mtime_ns
        hit = _cache.get(doc["path"])
        if hit and hit[0] == stamp:
            return hit[1]
        text = read_md(full, warn=False)
    except OSError:
        return []
    rows = [{**entry, "section": heading, "sheet": doc.get("title") or name, "path": doc["path"]}
            for heading, entries in parse_sheet(text) for entry in entries]
    _cache[doc["path"]] = (stamp, rows)
    return rows


def _haystack(entry: dict) -> str:
    parts = [entry["value"], entry["glyph"], entry["title"], entry["desc"], " ".join(entry["meta"]),
             " ".join(c[0] for c in entry["codes"]), entry["section"], entry["sheet"]]
    return " ".join(p for p in parts if p).lower()


def _rank(entry: dict, query: str, terms: list[str]) -> int:
    value = entry["value"].lower()
    if value == query:
        return 3
    if value.startswith(query) or entry["title"].lower() == query:
        return 2
    return 1 if any(t in entry["title"].lower() for t in terms) else 0


def find(query: str, limit: int = 4) -> list[dict]:
    """Entries whose text holds every word of the query, best match first; each carries what Enter copies."""
    query = (query or "").strip().lower()
    terms = re.split(r"\s+", query)[:MAX_QUERY_TERMS] if query else []
    if not terms:
        return []
    scored = []
    for entry in sheet_entries():
        if all(t in _haystack(entry) for t in terms):
            scored.append((_rank(entry, query, terms), entry))
    scored.sort(key=lambda pair: -pair[0])
    return [{"copy": e["value"], "glyph": e["glyph"], "title": e["title"], "desc": e["desc"],
             "section": e["section"], "sheet": e["sheet"], "path": e["path"], "command": bool(e.get("command"))}
            for _, e in scored[:limit]]
