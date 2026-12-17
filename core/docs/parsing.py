"""File reading, collection and metadata extraction for markdown documents."""

import functools
import logging
import re
from pathlib import Path, PurePosixPath
from core.docs.constants import SKIP_DIRS, SKIP_FILES
from core.docs.constants import EXTERNAL_EXTS
from core.log import get_logger


logger = get_logger("docs")


# Text of files already read, keyed by path and invalidated by mtime/size.
_md_cache: dict[str, tuple[int, int, str]] = {}


def posix_rel(rel) -> str:
    """Relative path as a forward-slash string."""
    return str(rel).replace("\\", "/")


def under_prefix(rel_posix: str, prefix: str) -> bool:
    """True when rel_posix is prefix itself or nested below it ('' matches all)."""
    return not prefix or rel_posix == prefix or rel_posix.startswith(prefix + "/")


def norm_prefix(dir_prefix) -> str:
    """Normalize a directory prefix the way PurePosixPath does; root is ''."""
    s = str(PurePosixPath(dir_prefix)) if dir_prefix else ""
    return "" if s == "." else s


def read_md(path: Path, warn: bool = True) -> str:
    """Read a markdown file with encoding fault tolerance.

    Uses UTF-8 with replacement characters for undecodable bytes.
    Logs a warning when replacement occurs (unless warn is False) so bad
    files are discoverable without crashing the build. A leading UTF-8
    byte-order mark is dropped so it never reaches the renderer or an edit.
    """
    key = str(path)
    st = path.stat()
    cached = _md_cache.get(key)
    if cached and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return cached[2]
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    if warn and "\ufffd" in text:
        logger.warning("encoding issue (non-UTF-8 bytes replaced): %s", path)
    _md_cache[key] = (st.st_mtime_ns, st.st_size, text)
    return text


def collect_files(root: Path) -> list[Path]:
    """Walk the hyperspace root and return a sorted list of relative paths.

    Markdown is collected globally (every *.md under the root). Supported
    non-md file types are collected only under the .external/ prefix - the
    external directory accepts dropped-in files of assorted types, but the
    rest of hyperspace stays markdown-only so arbitrary files never leak into
    work/, research/, etc.
    """

    files = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if any(p in SKIP_DIRS for p in rel.parts):
            continue
        if path.name in SKIP_FILES:
            continue
        files.append(rel)

    # .external/-scoped non-md discovery (recursive, so nested files like
    # .external/scripts/*.sql are found and later flattened into the index).
    external_dir = root / ".external"
    if external_dir.is_dir():
        for path in sorted(external_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in EXTERNAL_EXTS:
                continue
            if path.name in SKIP_FILES:
                continue
            files.append(path.relative_to(root))

    return files


def get_title(md_text: str, fallback: str) -> str:
    m = re.match(r"^#\s+(.+)$", md_text, re.MULTILINE)
    return m.group(1).strip() if m else fallback


def extract_dates(md_text: str) -> dict[str, str | None]:
    """Extract Created/Updated/Date metadata from markdown text (memoized)."""
    return dict(_extract_dates_cached(md_text))


@functools.lru_cache(maxsize=4096)
def _extract_dates_cached(md_text: str) -> dict[str, str | None]:
    """Extract Created/Updated/Date metadata from markdown text.

    Returns dict with 'created' and 'updated' keys (datetime strings or None).
    Supported formats:
      Created: 2026-02-17              -> 2026-02-17T00:00
      Created: 2026-02-17T14:30       -> 2026-02-17T14:30
      - Created: 2026-02-17            -> 2026-02-17T00:00
      Date: 2026-02-26                 -> 2026-02-26T00:00
      Updated: 2026-02-18T09:15       -> 2026-02-18T09:15
      Last updated: 2026-04-20 (...)   -> 2026-04-20T00:00
      **Last Updated:** February 13, 2026 -> 2026-02-13T00:00
    """
    MONTHS = {
        "january": "01", "february": "02", "march": "03", "april": "04",
        "may": "05", "june": "06", "july": "07", "august": "08",
        "september": "09", "october": "10", "november": "11", "december": "12",
    }
    dates = {"created": None, "updated": None}

    # ISO datetime pattern: YYYY-MM-DD or YYYY-MM-DDTHH:MM
    iso_pat = r"(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}))?"
    # "Month DD, YYYY" pattern
    long_pat = r"([A-Z][a-z]+)\s+(\d{1,2}),?\s+(\d{4})"

    def _normalize(date_str, time_str=None):
        """Normalize to YYYY-MM-DDTHH:MM format."""
        return f"{date_str}T{time_str}" if time_str else f"{date_str}T00:00"

    for line in md_text.splitlines()[:30]:  # only scan top of document
        stripped = line.strip().lstrip("- *")

        # Created / Date -> created
        m = re.match(r"(?:Created|Date)\s*:\s*" + iso_pat, stripped, re.IGNORECASE)
        if m:
            dates["created"] = _normalize(m.group(1), m.group(2))
            continue

        # Updated / Last updated -> updated (ISO)
        m = re.match(r"(?:Last\s+)?Updated\s*:\s*" + iso_pat, stripped, re.IGNORECASE)
        if m:
            dates["updated"] = _normalize(m.group(1), m.group(2))
            continue

        # Updated with long date: **Last Updated:** February 13, 2026
        m = re.match(r"(?:\*\*)?(?:Last\s+)?Updated(?:\*\*)?\s*:?\s*" + long_pat, stripped, re.IGNORECASE)
        if m:
            month_str = m.group(1).lower()
            if month_str in MONTHS:
                dates["updated"] = _normalize(f"{m.group(3)}-{MONTHS[month_str]}-{int(m.group(2)):02d}")
            continue

    return dates


def sort_date(dates_dict: dict[str, str | None]) -> tuple[str, str | None]:
    """Return the best datetime string for sorting (prefer updated over created).
    Returns a tuple (datetime_str, label) where label is 'updated' or 'created'.
    When created == updated the document has never been meaningfully updated,
    so the label is 'created' to distinguish new docs from edited ones.
    Undated docs get ('0000-00-00T00:00', None) so they sort last in descending order.
    """
    if dates_dict["updated"]:
        # If created and updated are identical, the doc was just born - label as created
        if dates_dict["created"] and dates_dict["updated"] == dates_dict["created"]:
            return (dates_dict["updated"], "created")
        return (dates_dict["updated"], "updated")
    if dates_dict["created"]:
        return (dates_dict["created"], "created")
    return ("0000-00-00T00:00", None)


def pad2(n: int) -> str:
    """Zero-pad a count readout to two digits: 1 -> '01', 12 -> '12'."""
    return f"{n:02d}"


def display_date(datetime_str: str) -> str:
    """Format a datetime string for HTML display.

    '2026-04-29T15:30' -> '2026-04-29 15:30'
    '2026-04-29T00:00' -> '2026-04-29 00:00'
    '0000-00-00T00:00' -> ''
    """
    if not datetime_str or datetime_str.startswith("0000"):
        return ""
    date_part, _, time_part = datetime_str.partition("T")
    if time_part:
        return f"{date_part} {time_part}"
    return date_part


def _extract_tags_from_text(md_text):
    """Extract tags from markdown metadata (Tags:, Technologies:, or Related: lines)."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r'(?:Tags|Technologies|Related)\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            tags = [t.strip().strip('`').strip() for t in raw.split(",")]
            return [t.lower() for t in tags if t]
    return []


def _extract_status_from_text(md_text):
    """Extract Status metadata from markdown text header."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r'Status\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _extract_type_from_text(md_text):
    """Extract Type metadata (Personal/Professional) from markdown text header."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r'Type\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _extract_assignee_from_text(md_text):
    """Extract Assignee metadata from markdown text header."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r'Assignee\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _extract_horizon_from_text(md_text):
    """Extract Horizon metadata from markdown text header."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r'Horizon\s*:\s*(.+)', stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


# --- App-group inference from tags ---

_APP_GROUP_RULES = [
    # (group_label, group_key, matching_tags)
    ("Portal CMS", "portal-cms", {"portal-cms"}),
    ("Portal", "portal", {"portal"}),
    ("Hyperspace", "hyperspace", {"hypervisor", "hyperspace"}),
    ("Infrastructure", "infrastructure", {"terraform", "infrastructure", "devops", "azure-devops", "rds"}),
]


# --- Computed metadata badges ---

STALE_THRESHOLD_DAYS = 30
