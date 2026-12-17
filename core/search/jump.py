"""Exact jumps: a work ID or a file name resolves to catalog documents without the index service."""

import re

from core.docs import catalog

WORK_ID = re.compile(r"^(wi[-\s]?)?(\d{1,6})$", re.IGNORECASE)
MAX_JUMPS = 3


def parse_work_id(query: str) -> tuple[str, bool] | None:
    """(work ID, True) for prefixed input such as "wi-12", (work ID, False) for a bare number, else None."""
    match = WORK_ID.match((query or "").strip())
    if not match:
        return None
    return f"WI-{int(match.group(2))}", bool(match.group(1))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _file_rank(entry: dict, wanted: str) -> int:
    """0 for a full path match, 1 for the file name, 2 for the title slug, 3 for no match."""
    path = entry["path"].lower()
    stem = path.rsplit("/", 1)[-1].removesuffix(".md")
    if path.removesuffix(".md") == wanted or path == wanted:
        return 0
    if _slug(stem) == wanted:
        return 1
    return 2 if _slug(entry.get("title") or "") == wanted else 3


def resolve(query: str) -> list[dict]:
    """Documents the query names exactly, as {'path', 'via'} with via 'id' or 'file'; best first."""
    query = (query or "").strip()
    if not query or len(query) > 300:
        return []
    entries = [e for e in catalog.all_entries() if e.get("type") != "template"]
    parsed = parse_work_id(query)
    if parsed:
        hit = [e for e in entries if (e.get("work_id") or "").upper() == parsed[0]]
        if hit:
            return [{"path": hit[0]["path"], "via": "id"}]
    wanted = _slug(query.replace("\\", "/").removesuffix(".md")) if "/" not in query else query.lower().replace("\\", "/").removesuffix(".md")
    if len(wanted) < 3:
        return []
    ranked = sorted(((_file_rank(e, wanted), e["path"]) for e in entries), key=lambda r: (r[0], r[1]))
    return [{"path": path, "via": "file"} for rank, path in ranked if rank < 3][:MAX_JUMPS]
