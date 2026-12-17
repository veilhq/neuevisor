"""Conflict-checked, atomic writes to documents inside the workspace."""

import hashlib
import os
import tempfile
from pathlib import Path

import config
from core.docs.safe_path import resolve_doc


def hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def disk_hash(full: Path) -> str | None:
    """Hash of the file as it is on disk right now, or None when it is missing."""
    try:
        return hash_bytes(full.read_bytes())
    except OSError:
        return None


def read_for_edit(rel_path: str) -> dict:
    """The raw text of a document and the hash a later save must present."""
    rel, full = resolve_doc(rel_path)
    if not full.is_file():
        return {"error": "not found", "path": rel}
    data = full.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return {"error": "not valid UTF-8, so it cannot be edited here", "path": rel}
    return {"path": rel, "text": text, "hash": hash_bytes(data)}


def atomic_write(full: Path, data: bytes) -> None:
    """Write through a temp file in the same folder, then replace: a crash never leaves half a file."""
    full.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=full.parent, prefix=f".{full.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, full)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save(rel_path: str, text: str, base_hash: str | None, force: bool = False) -> dict:
    """Save text when the file still matches base_hash; otherwise answer with a conflict."""
    rel, full = resolve_doc(rel_path)
    if not isinstance(text, str):
        return {"error": "text must be a string", "path": rel}
    data = text.encode("utf-8")
    if len(data) > config.MAX_DOC_BYTES:
        return {"error": "document is too large to save", "path": rel}
    current = disk_hash(full)
    if current != base_hash and not force and not (current is None and base_hash is None):
        return {"conflict": True, "path": rel, "hash": current}
    try:
        atomic_write(full, data)
    except OSError as exc:
        return {"error": f"save failed: {exc}", "path": rel}
    return {"ok": True, "path": rel, "hash": hash_bytes(data)}
