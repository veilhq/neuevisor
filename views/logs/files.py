"""Log folder listing and tailing with the filename kept inside the chosen folder."""

from datetime import datetime
from pathlib import Path

import config

SOURCES = ("workspace", "neuevisor")
TAIL_LINES = 200
TAIL_BLOCK = 8192
MAX_READ_BYTES = 262144
MAX_LINE_CHARS = 2000


def _folder(source) -> Path | None:
    if source == "workspace":
        return config.WORKSPACE_LOG_DIR
    if source == "neuevisor":
        return config.LOG_DIR
    return None


def resolve(source, name) -> Path | None:
    """The *.log file inside the source folder, or None for anything else (separators, escapes, other suffixes)."""
    folder = _folder(source)
    if folder is None or not isinstance(name, str) or not name or name != Path(name).name:
        return None
    if not name.lower().endswith(".log"):
        return None
    try:
        path = (folder / name).resolve()
        path.relative_to(folder.resolve())
    except (OSError, ValueError):
        return None
    return path if path.is_file() else None


def list_logs() -> dict:
    """Per source, the *.log files newest first; rotation backups (.log.1) are not listed."""
    out = {}
    for source in SOURCES:
        files = []
        folder = _folder(source)
        try:
            candidates = [p for p in folder.glob("*.log") if p.is_file()]
        except OSError:
            candidates = []
        for path in candidates:
            try:
                stat = path.stat()
            except OSError:
                continue
            files.append({"name": path.name, "size": stat.st_size,
                          "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                          "mtime": stat.st_mtime})
        files.sort(key=lambda f: f["mtime"], reverse=True)
        for f in files:
            del f["mtime"]
        out[source] = files
    return {"ok": True, "sources": out}


def _initial(handle, size):
    """The last TAIL_LINES complete lines and the offset just past the last newline."""
    start, data = size, b""
    while start > 0 and data.count(b"\n") <= TAIL_LINES and size - start < MAX_READ_BYTES:
        start = max(0, start - TAIL_BLOCK)
        handle.seek(start)
        data = handle.read(size - start)
    if start > 0:
        first = data.find(b"\n")
        start, data = (start + first + 1, data[first + 1:]) if first >= 0 else (size, b"")
    end = data.rfind(b"\n")
    if end < 0:
        return [], (start if data else size)
    return data[:end].split(b"\n")[-TAIL_LINES:], start + end + 1


def _decode(raw_lines):
    return [raw.decode("utf-8", "replace").rstrip("\r")[:MAX_LINE_CHARS] for raw in raw_lines]


def tail_log(source, name, offset=None) -> dict:
    """Initial call (offset None): the last lines. Later calls: complete lines after offset.

    "reset" is true when the file shrank or was replaced, so the reader starts over.
    """
    path = resolve(source, name)
    if path is None:
        return {"ok": False, "reason": "not_found"}
    try:
        with path.open("rb") as handle:
            size = path.stat().st_size
            reset = offset is None or not isinstance(offset, int) or offset < 0 or offset > size
            if reset:
                raw, consumed = _initial(handle, size)
                return {"ok": True, "reset": True, "lines": _decode(raw), "offset": consumed, "size": size}
            handle.seek(offset)
            data = handle.read(min(size - offset, MAX_READ_BYTES))
    except OSError:
        return {"ok": False, "reason": "unreadable"}
    end = data.rfind(b"\n")
    if end < 0:
        return {"ok": True, "reset": False, "lines": [], "offset": offset, "size": size}
    return {"ok": True, "reset": False, "lines": _decode(data[:end].split(b"\n")),
            "offset": offset + end + 1, "size": size}
