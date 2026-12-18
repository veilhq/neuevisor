"""Markdown table and date helpers for the roadmap source docs."""

import calendar
import re
from datetime import date

_MONTHS = {name.lower(): idx for idx, name in enumerate(calendar.month_abbr) if name}


def clean_cell(text: str) -> str:
    """Strip bold, strike, code and link markup from a table cell."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("~~", "").replace("`", "")
    return " ".join(text.split())


def is_struck(text: str) -> bool:
    """True when the cell's content opens with a strikethrough."""
    return text.strip().lstrip("*").startswith("~~")


def _split_row(line: str) -> list[str]:
    body = line.strip().strip("|").replace("\\|", "\x00")
    return [cell.replace("\x00", "|").strip() for cell in body.split("|")]


def read_tables(text: str) -> list[dict]:
    """Every markdown table as {"headings": {level: text}, "header": [names], "rows": [[raw cells]]}."""
    tables, headings, current = [], {}, None
    for line in text.splitlines():
        heading = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if heading:
            level = len(heading.group(1))
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = clean_cell(heading.group(2))
            current = None
            continue
        stripped = line.strip()
        if not stripped.startswith("|"):
            current = None
            continue
        cells = _split_row(stripped)
        if current is None:
            current = {"headings": dict(headings), "header": [clean_cell(c) for c in cells], "rows": []}
            tables.append(current)
        elif not all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in cells if c.strip()):
            current["rows"].append(cells)
    return tables


def col(header: list[str], *names: str):
    """Index of the first header cell starting with any of names, else None."""
    lowered = [h.lower() for h in header]
    for name in names:
        for idx, cell in enumerate(lowered):
            if cell.startswith(name.lower()):
                return idx
    return None


def cell(row: list[str], idx) -> str:
    return row[idx] if idx is not None and idx < len(row) else ""


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "lane"


def month_num(token: str):
    return _MONTHS.get(token.strip().lower()[:3])


def first_day(year: int, month: int) -> date:
    return date(year, month, 1)


def last_day(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def parse_month(text: str):
    """'Dec 2026' -> (2026, 12); anything else -> None."""
    match = re.fullmatch(r"([A-Za-z]{3,9})\s+(\d{4})", clean_cell(text))
    if not match or not month_num(match.group(1)):
        return None
    return int(match.group(2)), month_num(match.group(1))


def parse_phase_range(text: str):
    """A phase cell as (start, end, open_ended): 'Oct 2026', 'Oct-Nov 2026', 'Dec 2026-May 2027', 'Aug 2027 on'."""
    value = clean_cell(text)
    if value in ("", "-"):
        return None
    on = re.fullmatch(r"(.+?)\s+on", value)
    if on:
        month = parse_month(on.group(1))
        return (first_day(*month), None, True) if month else None
    single = parse_month(value)
    if single:
        return first_day(*single), last_day(*single), False
    match = re.fullmatch(r"([A-Za-z]{3,9})(?:\s+(\d{4}))?\s*-\s*([A-Za-z]{3,9})\s+(\d{4})", value)
    if not match:
        return None
    start_m, end_m = month_num(match.group(1)), month_num(match.group(3))
    end_y = int(match.group(4))
    if not start_m or not end_m:
        return None
    start_y = int(match.group(2)) if match.group(2) else (end_y if start_m <= end_m else end_y - 1)
    return first_day(start_y, start_m), last_day(end_y, end_m), False


def parse_plan_target(text: str):
    """A story plan target ('Dec 18, 2026' or 'Dec 2026') as a date; 'Start Apr 2027' names no due date."""
    value = clean_cell(text)
    day = re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", value)
    if day and month_num(day.group(1)):
        try:
            return date(int(day.group(3)), month_num(day.group(1)), int(day.group(2)))
        except ValueError:
            return None
    month = parse_month(value)
    return last_day(*month) if month else None


def parse_points(text: str):
    match = re.fullmatch(r"~?(\d+)", clean_cell(text))
    return int(match.group(1)) if match else None
