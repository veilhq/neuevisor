"""Resolve a document path from outside input, refusing anything beyond the workspace root."""

from pathlib import Path

import config


class PathRejected(ValueError):
    """The path is not a markdown file inside the workspace."""


def resolve_doc(rel_path) -> tuple[str, Path]:
    """Return (posix relative path, absolute path) for a markdown file under the workspace root."""
    if not isinstance(rel_path, str) or not rel_path or "\x00" in rel_path or len(rel_path) > 400:
        raise PathRejected("invalid path")
    cleaned = rel_path.replace("\\", "/")
    if cleaned.startswith("/") or ":" in cleaned or ".." in cleaned.split("/"):
        raise PathRejected("path escapes the workspace")
    if not cleaned.lower().endswith(".md"):
        raise PathRejected("not a markdown document")
    root = config.WORKSPACE_ROOT.resolve()
    full = (root / cleaned).resolve()
    try:
        inside = full.relative_to(root).as_posix()
    except ValueError:
        raise PathRejected("path escapes the workspace") from None
    return inside, full
