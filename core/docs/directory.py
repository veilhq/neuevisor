"""Directory pages: one folder of the document catalog with its counts, subfolders and newest files."""

import config
from core.docs import catalog

NEWEST_LIMIT = 6


def _in(entry: dict, folder: str) -> bool:
    return not folder or entry["directory"] == folder or entry["directory"].startswith(folder + "/")


def _stamp(entry: dict) -> str:
    return entry.get("updated") or entry.get("created") or ""


def _norm(path) -> str | None:
    if path is None:
        return ""
    if not isinstance(path, str) or len(path) > 300:
        return None
    clean = path.replace("\\", "/").strip("/")
    return None if any(part in ("", ".", "..") for part in clean.split("/")) and clean else clean


def list_directory(path="") -> dict:
    """The folder named by `path` (empty for the workspace root); error when no document lives under it."""
    folder = _norm(path)
    if folder is None:
        return {"error": "bad path"}
    entries = [e for e in catalog.all_entries() if e.get("type") != "template" and _in(e, folder)]
    if not entries:
        return {"error": "no such folder", "path": folder}
    subs: dict[str, list[dict]] = {}
    direct = []
    prefix = folder + "/" if folder else ""
    for entry in entries:
        rest = entry["directory"][len(prefix):] if entry["directory"] != folder else ""
        if rest:
            subs.setdefault(rest.split("/")[0], []).append(entry)
        else:
            direct.append(entry)
    direct.sort(key=_stamp, reverse=True)
    parts = folder.split("/") if folder else []
    root_name = config.WORKSPACE_ROOT.name.lstrip(".")
    return {
        "path": folder,
        "name": parts[-1] if parts else root_name,
        "description": config.FOLDER_DESCRIPTIONS.get(folder, ""),
        "crumbs": [{"name": root_name, "path": ""}] + [
            {"name": p, "path": "/".join(parts[:i + 1])} for i, p in enumerate(parts)],
        "count": len(entries),
        "latest": max((_stamp(e) for e in entries), default=""),
        "folders": sorted(({"name": n, "path": prefix + n, "count": len(v),
                            "latest": max((_stamp(e) for e in v), default="")} for n, v in subs.items()),
                          key=lambda f: f["name"]),
        "files": [{"path": e["path"], "title": e["title"], "type": e["type"], "status": e.get("status"),
                   "updated": _stamp(e)} for e in direct[:NEWEST_LIMIT]],
        "more": max(0, len(direct) - NEWEST_LIMIT) if folder else 0,
        "direct": len(direct),
    }
