"""Catalog snapshot on disk: one file read restores the catalog so the window opens before the docs are read."""

import json
import os
import threading

from config import CATALOG_SNAPSHOT_FILE, WORKSPACE_ROOT
from core.docs import catalog
from core.docs.backlinks import link_graph, set_link_graph
from core.docs.live import emit_change

VERSION = 1


def save() -> bool:
    """Write the current catalog and link graph; True when the file was written."""
    data = {"version": VERSION, "root": str(WORKSPACE_ROOT), "entries": catalog.all_entries(),
            "outlinks": {source: sorted(targets) for source, targets in link_graph().items()}}
    tmp = CATALOG_SNAPSHOT_FILE.with_name(CATALOG_SNAPSHOT_FILE.name + ".tmp")
    try:
        CATALOG_SNAPSHOT_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, CATALOG_SNAPSHOT_FILE)
        return True
    except (OSError, TypeError, ValueError):
        return False


def load() -> bool:
    """Install the saved catalog and link graph; False when there is no usable snapshot for this root."""
    try:
        data = json.loads(CATALOG_SNAPSHOT_FILE.read_text(encoding="utf-8"))
        if data.get("version") != VERSION or data.get("root") != str(WORKSPACE_ROOT):
            return False
        entries = [e for e in data["entries"] if isinstance(e, dict) and isinstance(e.get("path"), str)]
        outlinks = {source: set(targets) for source, targets in data["outlinks"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    catalog.install_entries(entries)
    set_link_graph(outlinks)
    return True


def changed_paths(before: list[dict], after: list[dict]) -> list[str]:
    """Paths added, removed or changed between two catalog listings."""
    old = {e["path"]: e for e in before}
    new = {e["path"]: e for e in after}
    return sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))


def refresh() -> list[str]:
    """Rebuild from disk, save a fresh snapshot, and report each path that differed from the snapshot."""
    before = catalog.all_entries()
    catalog.rebuild_index()
    save()
    paths = changed_paths(before, catalog.all_entries())
    for path in paths:
        emit_change(path)
    return paths


def refresh_in_background() -> threading.Thread:
    """Run refresh() on a daemon thread."""
    thread = threading.Thread(target=refresh, name="catalog-refresh", daemon=True)
    thread.start()
    return thread
