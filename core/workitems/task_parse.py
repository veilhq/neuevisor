"""Task and file reference parsing for work items."""

import re
from core.workitems.claims_extract import _extract_section


# ---------------------------------------------------------------------------
# Reference extraction
# ---------------------------------------------------------------------------

_TASK_RE = re.compile(r'^\s*-\s*\[([ xX])\]\s*(.+)$')


# Backticked path containing a slash - the repo-relative form work items use.
_PATH_RE = re.compile(r'`([\w\-.]+(?:/[\w\-.]+)+\.\w{1,6})`')


_EXT = r'py|js|jsx|ts|tsx|css|json|tf|tfvars|md|yml|yaml|cjs|html|config|sh'


# Bare or backticked filename with a recognised extension.
_FILENAME_RE = re.compile(r'\b([\w\-]+\.(?:' + _EXT + r'))\b')


# Backticked identifier, optionally with call parens. 3-char minimum avoids
# matching noise like `id` or `ok`.
_SYMBOL_RE = re.compile(r'`([A-Za-z_][A-Za-z0-9_]{2,})\(?\)?`')


# Verbs whose completion is proven by absence rather than presence.
_REMOVAL_VERBS = (
    "remove", "delete", "drop", "prune", "strip", "eliminate",
    "decommission", "unregister", "revert",
)


# Verbs implying the target already exists. An add record is then the wrong
# shape of evidence: One item's "Rewrite `MessageBoard.js` as a pure consumer of
# context state" matched another item's branch *creating* that file. Both branches belong
# to the same author, so candidate selection cannot separate them - the verb can.
_MODIFY_VERBS = (
    "rewrite", "convert", "replace", "refactor", "update", "extend",
    "migrate", "modify", "adjust", "rework", "wire", "rename",
)


# Rename tasks state both sides of the change, and which side is present in the
# file is the whole answer. Old side still there means not done; new side there
# means done. Without this the two collapse into one "file contains a cited
# symbol" signal, which reads as partial progress when it is actually evidence of
# no progress - A "Rename `student_count` -> `participant_count`" is
# reported as `likely` while `student_count` is still in the file.
_RENAME_ARROW_RE = re.compile(r'`([^`]+)`\s*(?:\u2192|->|=>)\s*`([^`]+)`')


_RENAME_FROM_TO_RE = re.compile(r'\bfrom\s+`([^`]+)`\s+to\s+`([^`]+)`', re.I)


def _rename_pair(text: str) -> tuple[str, str] | None:
    """The (old, new) strings of an *identifier* rename, if the task states both.

    Raw backtick contents are used as needles rather than parsed identifiers,
    because the values are often not bare symbols - one task renames
    `data-testid="student-count-input"`, quotes included, which searches fine
    literally but would not survive identifier tokenisation.

    File moves are deliberately excluded. a task writes "move
    `seed_data/autho.json` -> `0025_baseline_autho.json`", which is the same
    arrow shape but a path pair, and searching file *content* for a filename
    proves nothing. Moves are proven by git rename records instead, which the
    diff branch already handles.
    """
    for pattern in (_RENAME_ARROW_RE, _RENAME_FROM_TO_RE):
        m = pattern.search(text)
        if not m:
            continue
        old, new = m.group(1).strip(), m.group(2).strip()
        if not old or not new or old == new:
            continue
        if any(_looks_like_path(s) for s in (old, new)):
            return None
        return old, new
    return None


def _looks_like_path(s: str) -> bool:
    """True if the string is a file path or filename rather than an identifier."""
    return "/" in s or bool(re.search(r'\.(?:' + _EXT + r')$', s, re.I))


def _leading_clause(text: str) -> str:
    """The task's opening clause, with any bold label stripped.

    Tasks commonly read "**Range lambda - writes**: Add ...", so the label has to
    come off before the verb is readable.
    """
    body = re.sub(r'^\s*\*\*[^*]+\*\*\s*:?\s*', '', text).strip()
    return re.split(r'[`,:(]', body, maxsplit=1)[0].lower()


def _is_removal(text: str) -> bool:
    """True if the task's *primary* action is taking something away.

    Only the leading verb counts. Scanning the whole line matches incidental
    mentions: One item's "Add `api_classroom_message.py` handling create, pin
    toggle, and delete (delete_item)" is an addition, but a whole-line scan sees
    "delete" and inverts the verdict.
    """
    head = _leading_clause(text)
    return any(re.search(r'\b' + v, head) for v in _REMOVAL_VERBS)


def _is_modification(text: str) -> bool:
    """True if the task's primary action presumes the target already exists."""
    head = _leading_clause(text)
    return any(re.search(r'\b' + v, head) for v in _MODIFY_VERBS)


# Repo hints from the bold-label convention this corpus uses: "**CMS**: ...",
# "**Portal - proxy write endpoints**: ...", "**Range TF - table**: ...".
# Without these, basename matching crosses repos - A "**CMS**: Create
# permissions/migrations/..." matched a cyber-portal rename of the same
# basename, which would have wrongly marked the task complete.
_REPO_HINTS = (
    (re.compile(r'\bcms\b', re.I), "portal-cms"),
    (re.compile(r'\brange\b', re.I), "cyber-range-api"),
    (re.compile(r'\bportal\b', re.I), "cyber-portal"),
)


def _repo_hint(text: str) -> str | None:
    """Repo named by a task's leading bold label, if any.

    Only the label is consulted. Prose mentions of "portal" or "range" appear
    throughout task bodies and are not scoping statements.
    """
    m = re.match(r'^\s*\*\*([^*]+)\*\*', text)
    if not m:
        return None
    label = m.group(1)
    for pattern, repo in _REPO_HINTS:
        if pattern.search(label):
            return repo
    return None


def extract_task_refs(task_text: str) -> dict:
    """Pull the resolvable references out of one task line.

    Returns {paths, basenames, symbols, removal, assessable}. A task is
    assessable when it names at least one path or filename - a symbol alone is
    not enough to locate a file without a tree-wide search per symbol.
    """
    paths = _PATH_RE.findall(task_text)
    basenames = {p.rsplit("/", 1)[-1] for p in paths}
    basenames.update(_FILENAME_RE.findall(task_text))
    symbols = {s for s in _SYMBOL_RE.findall(task_text)
               if not re.search(r'\.(?:' + _EXT + r')$', s)}

    return {
        "paths": sorted(set(paths)),
        "basenames": sorted(basenames),
        "symbols": sorted(symbols),
        "removal": _is_removal(task_text),
        "modification": _is_modification(task_text),
        "rename": _rename_pair(task_text),
        "repo_hint": _repo_hint(task_text),
        "assessable": bool(paths or basenames),
    }


def extract_tasks(md_text: str) -> list[dict]:
    """Every task in the Tasks section, with line numbers and extracted refs.

    Line numbers are 1-based against the whole document, so a caller can edit
    the right checkbox without re-parsing.
    """
    tasks_block = _extract_section(md_text, "tasks")
    if not tasks_block:
        return []

    # Locate the block within the document to recover absolute line numbers.
    all_lines = md_text.splitlines()
    block_lines = tasks_block.splitlines()
    offset = 0
    for i in range(len(all_lines) - len(block_lines) + 1):
        if all_lines[i:i + len(block_lines)] == block_lines:
            offset = i
            break

    out = []
    for idx, line in enumerate(block_lines):
        m = _TASK_RE.match(line)
        if not m:
            continue
        checked = m.group(1).lower() == "x"
        text = m.group(2).strip()
        out.append({
            "line": offset + idx + 1,
            "checked": checked,
            "text": text,
            **extract_task_refs(text),
        })
    return out
