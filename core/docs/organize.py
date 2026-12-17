"""Organize actions on an existing document: delete, tag and move to done."""

from pathlib import PurePosixPath

import config
from core.conventions.registry import load_tags
from core.conventions.rules import VALID_TRANSITIONS
from core.crud.update import move_work_item, update_document
from core.docs import catalog, write
from core.docs.safe_path import resolve_doc
from core.docs.sync import sync


def delete_doc(rel_path: str) -> dict:
    """Remove the document file and drop it from the catalog and the search index."""
    rel, full = resolve_doc(rel_path)
    if not full.is_file():
        return {"error": "not found", "path": rel}
    try:
        full.unlink()
    except OSError as exc:
        return {"error": f"delete failed: {exc}", "path": rel}
    sync([rel])
    return {"ok": True, "path": rel}


def set_tags(rel_path: str, tags: list, base_hash: str | None = None) -> dict:
    """Replace the tags; when base_hash is given a changed file answers with a conflict first."""
    rel, full = resolve_doc(rel_path)
    if base_hash is not None and write.disk_hash(full) != base_hash:
        return {"conflict": True, "path": rel, "hash": write.disk_hash(full)}
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return {"error": "tags must be a list of names", "path": rel}
    result = update_document(rel, tags=tags)
    if result.get("success"):
        sync([rel])
    return result


def move_done(rel_path: str) -> dict:
    """Move a work item from to-do to done; backlinks in other documents are rewritten."""
    rel, _full = resolve_doc(rel_path)
    if not rel.startswith("work/to-do/"):
        return {"error": "only a work item in to-do can be moved to done", "path": rel}
    result = move_work_item(PurePosixPath(rel).stem)
    if result.get("success"):
        sync([result["old_path"], result["new_path"]])
    return result


def known_tags() -> list[str]:
    return sorted(load_tags())


def doc_options(rel_path: str) -> dict:
    """Status and tag choices for one document: every known status, the allowed next ones, the tag registry."""
    rel, full = resolve_doc(rel_path)
    entry = catalog.entry_for(rel) or {}
    current = entry.get("status")
    statuses = sorted(set(VALID_TRANSITIONS) | {s for v in VALID_TRANSITIONS.values() for s in v})
    return {"path": rel, "status": current, "statuses": statuses,
            "allowed": sorted(VALID_TRANSITIONS.get(current, set())), "tags": entry.get("tags") or [],
            "known_tags": known_tags(), "todo": rel.startswith("work/to-do/")}


def folders() -> list[str]:
    """Folders that hold documents, plus the default import folder, for the destination prompt."""
    found = {e.get("directory") or "" for e in catalog.all_entries()}
    found.add(config.IMPORT_FOLDER)
    return sorted(f for f in found if f)
