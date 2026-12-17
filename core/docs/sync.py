"""Bring the catalog, the index document and the search index up to date after a write."""

from pathlib import Path

import config
from core.docs import catalog
from core.docs.index_file import regenerate_index_file
from core.service import client


def sync(paths: list[str]) -> None:
    """Refresh each path in the catalog (dropping missing files), then ask the index service to follow."""
    root = config.WORKSPACE_ROOT.resolve()
    for rel in paths:
        if (root / rel).is_file():
            catalog.refresh_single(rel)
        else:
            catalog.remove_from_index(rel)
    regenerate_index_file()
    try:
        client.reindex(paths=list(paths))
    except (OSError, ValueError, client.ServiceError):
        pass


def folder_of(rel: str) -> str:
    return Path(rel).parent.as_posix()
