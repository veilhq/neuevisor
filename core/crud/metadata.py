"""Metadata block parsing and normalization used by migration."""

import re
from datetime import datetime
from pathlib import Path


# Canonical metadata field order
CANONICAL_ORDER = [
    "Created",
    "Updated",
    "Tags",
    "ID",
    "Type",
    "Status",
    "Project",
    "Severity",
    "Affected",
    "Related",
]


# ---------------------------------------------------------------------------
# Migration Engine
# ---------------------------------------------------------------------------

def _parse_metadata_block(lines: list[str]) -> tuple[int, int, list[dict]]:
    """Parse the metadata block from markdown lines.

    Returns:
        (start_index, end_index, parsed_fields)
        start_index: first metadata line index (after title + optional description)
        end_index: index of '---' separator (or last metadata line + 1)
        parsed_fields: list of {'key': str, 'value': str, 'original': str, 'line': int}
    """
    # Find title
    title_idx = None
    for i, line in enumerate(lines[:10]):
        if line.strip().startswith("# "):
            title_idx = i
            break

    if title_idx is None:
        return 0, 0, []

    # Pattern to detect metadata lines (dash-prefixed or bold or bare key: value)
    meta_patterns = [
        # - Key: value
        re.compile(r'^-\s+([A-Za-z][A-Za-z\s]*?)\s*:\s*(.*)$'),
        # **Key:** value (colon inside bold markers)
        re.compile(r'^\*\*([A-Za-z][A-Za-z\s]*?)\s*:\*\*\s*(.*)$'),
        # **Key**: value (colon outside bold markers)
        re.compile(r'^\*\*([A-Za-z][A-Za-z\s]*?)\*\*\s*:\s*(.*)$'),
        # Key: value (bare, no prefix)
        re.compile(r'^([A-Za-z][A-Za-z\s]*?)\s*:\s*(.+)$'),
    ]

    # Known metadata keys to distinguish from content
    KNOWN_KEYS = {
        "created", "updated", "date", "tags", "type", "status", "project",
        "severity", "affected", "related", "last updated", "doc_type", "id",
        "idea doc", "external story", "pr link", "pr author", "pr created",
    }

    def _is_meta_line(text: str) -> bool:
        """Check if a line matches a known metadata pattern."""
        for pat in meta_patterns:
            m = pat.match(text)
            if m and m.group(1).lower().strip() in KNOWN_KEYS:
                return True
        return False

    # Scan forward from title to find where metadata starts.
    # Skip blank lines and non-metadata text (description) until we hit metadata.
    meta_start = None
    i = title_idx + 1
    while i < min(len(lines), title_idx + 15):
        stripped = lines[i].strip()
        if stripped == "":
            i += 1
            continue
        if _is_meta_line(stripped):
            meta_start = i
            break
        # Non-metadata, non-blank line = description line. Skip and keep looking.
        i += 1

    if meta_start is None:
        return 0, 0, []

    # Now parse all consecutive metadata lines starting at meta_start
    fields: list[dict] = []
    meta_end = None
    i = meta_start

    while i < min(len(lines), title_idx + 30):
        stripped = lines[i].strip()

        # End markers
        if stripped == "---":
            meta_end = i
            break
        if stripped.startswith("## "):
            meta_end = i
            break

        # Empty line - check if more metadata follows
        if stripped == "":
            found_more = False
            for j in range(i + 1, min(len(lines), i + 3)):
                next_stripped = lines[j].strip()
                if next_stripped == "---" or next_stripped.startswith("## "):
                    break
                if next_stripped == "":
                    continue
                if _is_meta_line(next_stripped):
                    found_more = True
                    break
                else:
                    break
            if not found_more:
                meta_end = i
                break
            i += 1
            continue

        # Try to parse as metadata
        parsed = False
        for pat in meta_patterns:
            m = pat.match(stripped)
            if m:
                key = m.group(1).strip()
                value = m.group(2).strip()
                if key.lower() in KNOWN_KEYS:
                    fields.append({
                        "key": key,
                        "value": value,
                        "original": lines[i],
                        "line": i,
                    })
                    parsed = True
                    break
        if not parsed:
            # Non-metadata line reached - end of metadata
            meta_end = i
            break

        i += 1

    if meta_end is None:
        meta_end = i

    return meta_start, meta_end, fields


def _normalize_key(key: str) -> str:
    """Normalize a metadata key to canonical casing."""
    key_map = {
        "date": "Created",
        "created": "Created",
        "updated": "Updated",
        "last updated": "Updated",
        "tags": "Tags",
        "id": "ID",
        "type": "Type",
        "doc_type": "Type",
        "status": "Status",
        "project": "Project",
        "severity": "Severity",
        "affected": "Affected",
        "related": "Related",
        "idea doc": "Idea Doc",
        "external story": "External Story",
        "pr link": "PR Link",
        "pr author": "PR Author",
        "pr created": "PR Created",
    }
    return key_map.get(key.lower(), key.title())


def _normalize_date_value(value: str) -> str:
    """Normalize a date value to YYYY-MM-DDTHH:MM format."""
    # Already has time component
    if re.match(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}', value):
        return value

    # Date only: YYYY-MM-DD -> append T00:00
    m = re.match(r'(\d{4}-\d{2}-\d{2})', value)
    if m:
        return f"{m.group(1)}T00:00"

    # Leave non-standard formats untouched
    return value


def _get_file_created_time(full_path: Path) -> str:
    """Get file creation time as YYYY-MM-DDTHH:MM."""
    try:
        stat = full_path.stat()
        # Use the earlier of ctime and mtime
        ts = min(stat.st_ctime, stat.st_mtime)
        dt = datetime.fromtimestamp(ts)
        return dt.strftime("%Y-%m-%dT%H:%M")
    except OSError:
        return datetime.now().strftime("%Y-%m-%dT%H:%M")


def _get_tag_usage_counts() -> dict[str, int]:
    """Get tag usage counts across all indexed documents.

    Returns a dict mapping tag name to number of documents using it.
    """
    try:
        from core.docs.catalog import _index, _index_lock
        counts: dict[str, int] = {}
        with _index_lock:
            for entry in _index:
                for tag in entry.get("tags", []):
                    counts[tag] = counts.get(tag, 0) + 1
        return counts
    except Exception:
        return {}
