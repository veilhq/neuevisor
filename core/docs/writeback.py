"""Line edits that write a checkbox or a status back into a document through the checked save."""

import re
from datetime import datetime
from pathlib import PurePosixPath

from core.crud.helpers import validate_status_transition
from core.crud.update import move_work_item
from core.docs import write
from core.docs.parsing import _extract_status_from_text
from core.docs.safe_path import resolve_doc
from core.docs.sync import sync

TASK = re.compile(r"^(\s*(?:[-*+]|\d+[.)])\s+)\[([ xX])\](\s.*|)$")
STATUS = re.compile(r"^(\s*-\s*)Status\s*:.*$", re.IGNORECASE)
UPDATED = re.compile(r"^(\s*-\s*)(?:Last\s+)?Updated\s*:.*$", re.IGNORECASE)


def _replace(lines: list[str], i: int, content: str) -> None:
    """Swap the text of line i and keep its original line ending."""
    ending = lines[i][len(lines[i].rstrip("\r\n")):]
    lines[i] = content + ending


def _stamp(lines: list[str]) -> None:
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    for i, line in enumerate(lines[:40]):
        hit = UPDATED.match(line.rstrip("\r\n"))
        if hit:
            _replace(lines, i, f"{hit.group(1)}Updated: {now}")
            return


def _save_lines(rel: str, lines: list[str], base_hash: str) -> dict:
    result = write.save(rel, "".join(lines), base_hash)
    if result.get("ok"):
        sync([rel])
    return result


def save_doc(rel_path: str, text: str, base_hash: str | None, force: bool = False) -> dict:
    """Checked save of a whole document, then bring the catalog and search index up to date."""
    result = write.save(rel_path, text, base_hash, force)
    if result.get("ok"):
        sync([result["path"]])
    return result


def toggle_task(rel_path: str, line: int, checked: bool, base_hash: str) -> dict:
    """Set the checkbox on one source line (0-based) to checked or unchecked."""
    rel, _full = resolve_doc(rel_path)
    opened = write.read_for_edit(rel)
    if "error" in opened:
        return opened
    if opened["hash"] != base_hash:
        return {"conflict": True, "path": rel, "hash": opened["hash"]}
    lines = opened["text"].splitlines(keepends=True)
    if not isinstance(line, int) or not 0 <= line < len(lines):
        return {"error": "no such line", "path": rel}
    hit = TASK.match(lines[line].rstrip("\r\n"))
    if not hit:
        return {"error": "that line is not a task", "path": rel}
    _replace(lines, line, f"{hit.group(1)}[{'x' if checked else ' '}]{hit.group(3)}")
    _stamp(lines)
    return _save_lines(rel, lines, base_hash)


def set_status(rel_path: str, status: str, base_hash: str) -> dict:
    """Change the Status line after checking the transition; Complete on a work item moves it to done."""
    rel, _full = resolve_doc(rel_path)
    opened = write.read_for_edit(rel)
    if "error" in opened:
        return opened
    if opened["hash"] != base_hash:
        return {"conflict": True, "path": rel, "hash": opened["hash"]}
    if not isinstance(status, str) or not status.strip():
        return {"error": "status is required", "path": rel}
    current = _extract_status_from_text(opened["text"])
    error = validate_status_transition(current, status)
    if error:
        return {"error": error, "path": rel}
    if status == "Complete" and rel.startswith("work/to-do/"):
        moved = move_work_item(PurePosixPath(rel).stem)
        if moved.get("success"):
            sync([moved["old_path"], moved["new_path"]])
        return moved
    lines = opened["text"].splitlines(keepends=True)
    for i, text_line in enumerate(lines[:40]):
        if STATUS.match(text_line.rstrip("\r\n")):
            _replace(lines, i, f"- Status: {status}")
            _stamp(lines)
            return _save_lines(rel, lines, base_hash)
    return {"error": "this document has no Status line", "path": rel}
