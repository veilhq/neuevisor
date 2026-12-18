"""Blocks of Neuevisor's own preferences file, read whole and written one block at a time."""

import json
import os
import threading
from pathlib import Path

import config

_lock = threading.Lock()


def read_all(path: Path | None = None) -> dict:
    """The preferences file as a dict; empty when it is missing, unreadable or not an object."""
    try:
        data = json.loads(Path(path or config.PREFERENCES_FILE).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_block(name: str, path: Path | None = None) -> dict:
    """One top-level block; empty when it is absent or not an object."""
    block = read_all(path).get(name)
    return block if isinstance(block, dict) else {}


def _read_for_write(path: Path) -> dict:
    """The existing file as a dict; empty when it is missing, ValueError when it exists but is not a JSON object."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ValueError("preferences file is unreadable") from exc
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError("preferences file is not valid JSON; fix it before saving") from exc
    if not isinstance(data, dict):
        raise ValueError("preferences file is not a JSON object; fix it before saving")
    return data


def write_block(name: str, value: dict | None, path: Path | None = None) -> None:
    """Set or (with None) remove one block, keep every other block, and replace the file atomically.

    Raises ValueError, writing nothing, when the existing file cannot be parsed."""
    path = Path(path or config.PREFERENCES_FILE)
    with _lock:
        data = _read_for_write(path)
        if value is None:
            data.pop(name, None)
        else:
            data[name] = value
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="ascii")
        os.replace(temp, path)
