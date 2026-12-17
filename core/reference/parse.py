"""Parse a reference sheet (markdown tables and shell blocks) into entries grouped by section."""

import re

# Column whose cell is the copy value, in priority order.
VALUE_COLUMNS = ("named", "pattern", "flag", "code", "char", "character")
# Columns shown as a glyph beside the value rather than as a detail line.
GLYPH_COLUMNS = ("char", "character")
DESC_COLUMNS = ("description", "meaning", "matches", "purpose", "effect", "use case", "scenario", "likely cause")
# Columns holding a way to write the entry, mapped to the label shown on each copy target.
CODE_COLUMNS = {"alt code": "", "named": "", "numeric": "", "python": "py", "javascript": "js"}
EMPTY_CELLS = ("-", "\u2013", "\u2014")
SHELL_FENCES = ("bash", "sh", "shell", "powershell", "ps1")

_CELL_SPLIT = re.compile(r"(?<!\\)\|")
_SEPARATOR_ROW = re.compile(r"^\|?\s*:?-{2,}")
_TRAILING_COMMENT = re.compile(r"\s{2,}#\s?")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def _clean_cell(cell: str) -> str:
    text = _LINK.sub(r"\1", cell.strip().replace("\\|", "|")).replace("**", "")
    if len(text) >= 2 and text.startswith("`") and text.endswith("`"):
        text = text[1:-1]
    return text.replace("`", "")


def _split_row(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [_clean_cell(c) for c in _CELL_SPLIT.split(body)]


def _split_cells(headers: list[str], labels: list[str], cells: list[str], value_idx: int) -> tuple[str, str, list, list]:
    """Sort the non-value cells into glyph, title, codes and detail cells."""
    glyph = cells[value_idx] if headers[value_idx] in GLYPH_COLUMNS else ""
    title, rest, codes = "", [], []
    for i, cell in enumerate(cells):
        if not cell:
            continue
        if headers[i] in CODE_COLUMNS:
            for part in cell.split(" / "):
                # Alt codes copy as the digits typed on the numpad.
                codes.append((part, re.sub(r"\D", "", part) if headers[i] == "alt code" else part, CODE_COLUMNS[headers[i]]))
        elif i == value_idx:
            continue
        elif headers[i] in GLYPH_COLUMNS:
            glyph = cell
        elif headers[i] == "name":
            title = cell
        elif cell.split(" ")[0].lower() in ("yes", "no"):
            # A bare yes/no only reads with its column name.
            rest.append((headers[i], f"{labels[i].rstrip('?')}: {cell}"))
        else:
            rest.append((headers[i], cell))
    return glyph, title, codes, rest


def _row_entry(headers: list[str], cells: list[str]) -> dict | None:
    keys = [h.lower() for h in headers]
    # A lone dash means "none", except where the column holds the character itself.
    cells = ["" if c in EMPTY_CELLS and keys[i] not in GLYPH_COLUMNS else c for i, c in enumerate(cells)]
    value_idx = next((keys.index(k) for k in VALUE_COLUMNS if k in keys and cells[keys.index(k)]), None)
    if value_idx is None:
        value_idx = next((i for i, c in enumerate(cells) if c), None)
    if value_idx is None:
        return None
    glyph, title, codes, rest = _split_cells(keys, headers, cells, value_idx)
    # A named description column reads as prose; the remaining cells are detail.
    desc_idx = next((i for k in DESC_COLUMNS for i, (key, _) in enumerate(rest) if key == k), len(rest) - 1)
    desc = rest.pop(desc_idx)[1] if rest else ""
    if codes and not glyph and not title:
        # Without a glyph the key cell names the entry; its codes are what gets copied.
        if keys[value_idx] in CODE_COLUMNS:
            title, desc = desc, ""
        else:
            title = cells[value_idx]
    return {"value": glyph or cells[value_idx], "glyph": glyph, "title": title, "desc": desc,
            "meta": [cell for _, cell in rest], "codes": codes}


def _command_entry(line: str, last_comment: str) -> dict:
    parts = _TRAILING_COMMENT.split(line, maxsplit=1)
    desc = parts[1].strip() if len(parts) > 1 else last_comment
    return {"value": parts[0].strip(), "glyph": "", "title": "", "desc": desc, "meta": [], "codes": [], "command": True}


def parse_sheet(md_text: str) -> list[tuple[str, list[dict]]]:
    """Sections as (heading, entries) in document order; sections with no entries are dropped."""
    sections: list[tuple[str, list[dict]]] = []
    heading, headers, fence, last_comment = "", None, None, ""
    for raw in md_text.splitlines():
        stripped = raw.strip()
        if fence is not None:
            if stripped.startswith("```"):
                fence = None
            elif fence in SHELL_FENCES and stripped:
                if stripped.startswith("#"):
                    last_comment = stripped.lstrip("#").strip()
                else:
                    _target(sections, heading).append(_command_entry(stripped, last_comment))
            continue
        if stripped.startswith("```"):
            fence, last_comment, headers = stripped[3:].strip().lower(), "", None
        elif stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            heading = stripped[level:].strip() if level >= 2 else heading
            headers = None
        elif stripped.startswith("|"):
            headers = _table_line(sections, heading, headers, stripped)
        else:
            headers = None
    return [s for s in sections if s[1]]


def _target(sections: list, heading: str) -> list:
    if not sections or sections[-1][0] != heading:
        sections.append((heading, []))
    return sections[-1][1]


def _table_line(sections: list, heading: str, headers: list | None, line: str) -> list | None:
    """Handle one table row; returns the header cells that stay active for the next row."""
    if _SEPARATOR_ROW.match(line):
        return headers
    cells = _split_row(line)
    if headers is None:
        return cells
    entry = _row_entry(headers, (cells + [""] * len(headers))[:len(headers)])
    if entry:
        _target(sections, heading).append(entry)
    return headers
