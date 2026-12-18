"""The views block of Neuevisor's preferences file: which org-specific views are configured, and with what."""

import json
from pathlib import Path

import config

BLOCK = "views"
MAX_PRD_SOURCES = 20


def _block() -> dict:
    try:
        data = json.loads(config.PREFERENCES_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    block = data.get(BLOCK) if isinstance(data, dict) else None
    return block if isinstance(block, dict) else {}


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def workspace_file(rel) -> Path | None:
    """A configured doc path resolved under the workspace root; None when empty or outside it."""
    rel = _text(rel)
    if not rel:
        return None
    root = config.WORKSPACE_ROOT.resolve()
    try:
        path = (root / rel).resolve()
        path.relative_to(root)
    except (OSError, ValueError):
        return None
    return path


def roadmap() -> dict | None:
    """Roadmap sources and ADO identity, or None when no roadmap doc is configured."""
    raw = _block().get("roadmap")
    if not isinstance(raw, dict) or not _text(raw.get("roadmap_doc")):
        return None
    prds = []
    sources = raw.get("prd_sources")
    sources = sources[:MAX_PRD_SOURCES] if isinstance(sources, list) else []
    for entry in sources:
        if isinstance(entry, dict) and _text(entry.get("path")):
            prds.append({"path": _text(entry["path"]), "prefix": _text(entry.get("prefix")) or "PRD"})
    ado = raw.get("ado") if isinstance(raw.get("ado"), dict) else {}
    keywords = raw.get("lane_keywords") if isinstance(raw.get("lane_keywords"), dict) else {}
    return {
        "roadmap_doc": _text(raw["roadmap_doc"]),
        "story_plan_doc": _text(raw.get("story_plan_doc")),
        "prd_sources": prds,
        "lane_keywords": {k: v for k, v in keywords.items() if isinstance(k, str) and isinstance(v, str)},
        "ado": {k: _text(ado.get(k)) for k in ("org", "project", "team")},
    }


def range_environments() -> dict:
    """Environment key to base URL for the range view; entries that are not http(s) URLs are dropped."""
    raw = _block().get("range")
    envs = raw.get("environments") if isinstance(raw, dict) else None
    if not isinstance(envs, dict):
        return {}
    return {k: v.strip().rstrip("/") for k, v in envs.items()
            if isinstance(k, str) and k.strip() and isinstance(v, str) and v.strip().lower().startswith(("https://", "http://"))}


def available() -> dict:
    """What the shell shows in the command bar: roadmap and range only when configured, logs always."""
    return {"roadmap": roadmap() is not None, "range": sorted(range_environments()), "logs": True}
