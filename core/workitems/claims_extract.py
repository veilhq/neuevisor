"""Claim extraction from work item implementation notes."""

import re
from config import WORKSPACE_ROOT
from core.docs.parsing import read_md


# Regex: backtick-wrapped path, optionally followed by a line/line-range ref.
# Matches the real variants seen in existing work items:
#   `cyber-portal/api/apps/views.py` lines ~390-396
#   `portal-cms/app/components/layout/DefaultNavbar.js` line ~145
#   `cyber-portal/api/permissions/decorators.py` (~line 105)
#
# Requires at least one "/" inside the backticks - this is what distinguishes
# a real repo-relative path from a bare symbol/filename mention like
# `FAQViewSet.list` or `DefaultNavbar.js`, which show up frequently in prose
# alongside the real path and would otherwise be misidentified as claims.
_PATH_LINE_RE = re.compile(
    r'`([\w\-]+(?:/[\w\-.]+)+\.\w+)`'          # `repo/path/to/file.ext` (>=1 slash required)
    r'(?:\s*\(?~?\s*lines?\s*~?(\d+)(?:\s*-\s*(\d+))?\)?)?',  # optional line/range
    re.IGNORECASE,
)


# Regex: markdown table row containing a backtick-wrapped path in one cell
# and a "line N" / "lines N-M" / bare "N" or "N, M" reference in another cell.
# Matches the real variants seen in Design-section location tables:
#   | `Historic_Session_Log` | `api/historic_logs/models.py` line 16 | `user_id` (CharField) |
#   | `Course_Log` / `Content_Log` | `api/cms_logs/models.py` lines 63, 90 | `created_by_user_id` |
#
# Unlike _PATH_LINE_RE, the path and the line reference are not required to
# be adjacent - they can sit in the same table row (line) separated by other
# cell content (`|`). This regex scans the whole row for a path cell, then
# looks for a line reference anywhere later in the same row. A comma-
# separated list ("lines 63, 90") produces one claim per number; a dash
# range ("lines 16-20") produces a single start-end claim. See
# _extract_table_claims for the full splitting logic.
_TABLE_ROW_RE = re.compile(r'^\s*\|.*\|\s*$')


_TABLE_PATH_CELL_RE = re.compile(r'`([\w\-]+(?:/[\w\-.]+)+\.\w+)`')


_TABLE_LINE_REF_RE = re.compile(
    r'\blines?\s*~?(\d+)(?:\s*[-,]\s*(\d+))*',
    re.IGNORECASE,
)


# Rough identifier extractor for token-overlap verification: function/class
# names, decorator names, and short quoted strings mentioned near a claim.
_IDENTIFIER_RE = re.compile(r'@?\b[A-Za-z_][A-Za-z0-9_]{3,}\b')


# Common English words to exclude from identifier matching (avoids false
# "match" on words like "this", "that", "line").
_STOPWORDS = {
    "this", "that", "with", "from", "line", "lines", "file", "path", "does",
    "not", "the", "and", "for", "was", "are", "has", "have", "been", "note",
    "notes", "when", "what", "which", "into", "onto", "also", "only", "over",
}


# ---------------------------------------------------------------------------
# Work item resolution (mirrors the lookup pattern in intelligence.py)
# ---------------------------------------------------------------------------

def _resolve_work_item(slug: str) -> tuple[str | None, str | None]:
    """Resolve a slug or WI-N id to a relative path. Returns (rel_path, error)."""
    from core.conventions.registry import normalize_work_id
    from core.docs.catalog import get_index_lock, _index

    norm_id = normalize_work_id(slug)
    if norm_id:
        with get_index_lock():
            match = _index.get_by_work_id(norm_id)
        if match:
            return match["path"], None

        # Fallback: scan disk directly (handles empty index / startup race)
        for subdir in ("work/to-do", "work/done"):
            dir_path = WORKSPACE_ROOT / subdir.replace("/", "\\")
            if not dir_path.is_dir():
                continue
            for md_file in dir_path.glob("*.md"):
                try:
                    text = read_md(md_file)
                except (OSError, UnicodeDecodeError):
                    continue
                for line in text.splitlines()[:30]:
                    stripped = line.strip().lstrip("- ")
                    m = re.match(r'ID\s*:\s*(WI-\d+)', stripped, re.IGNORECASE)
                    if m and m.group(1).upper() == norm_id.upper():
                        return f"{subdir}/{md_file.name}", None
        return None, f"No work item found with ID '{slug}'."

    for candidate_dir in ("work/to-do", "work/done"):
        candidate = WORKSPACE_ROOT / candidate_dir / f"{slug}.md"
        if candidate.exists():
            return f"{candidate_dir}/{slug}.md", None

    return None, f"Work item '{slug}' not found in work/to-do/ or work/done/."


# ---------------------------------------------------------------------------
# Claim extraction
# ---------------------------------------------------------------------------

def _extract_section(md_text: str, section_name: str) -> str:
    """Extract the raw text of an H2 section by name (case-insensitive)."""
    lines = md_text.splitlines()
    start = None
    for i, line in enumerate(lines):
        m = re.match(r'^##\s+(.+)', line.strip())
        if m and m.group(1).strip().lower() == section_name.lower():
            start = i + 1
            break
    if start is None:
        return ""
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r'^#{1,2}\s+', lines[j].strip()):
            end = j
            break
    return "\n".join(lines[start:end])


def _extract_claims(text: str, source_section: str) -> list[dict]:
    """Extract file/line claims from a block of markdown text.

    Returns a list of dicts: {path, line_start, line_end, context, section}.
    `context` is the sentence/line the reference was found in, used later for
    token-overlap verification.

    Checks two shapes per line:
    1. Inline prose: `` `path` lines X-Y `` (path and line ref adjacent)
    2. Markdown table rows: a `` `path` `` cell plus a "line N" / "lines N-M"
       reference elsewhere in the same row (location tables in Design/
       Implementation Notes sections use this shape).
    """
    claims = []
    for line in text.splitlines():
        for m in _PATH_LINE_RE.finditer(line):
            path, line_start, line_end = m.group(1), m.group(2), m.group(3)
            claims.append({
                "path": path,
                "line_start": int(line_start) if line_start else None,
                "line_end": int(line_end) if line_end else (int(line_start) if line_start else None),
                "context": line.strip(),
                "section": source_section,
            })
        claims.extend(_extract_table_claims(line, source_section))
    return claims


def _extract_table_claims(line: str, source_section: str) -> list[dict]:
    """Extract claims from a single markdown table row.

    A table row may reference a path once but list multiple line numbers
    (e.g. "lines 63, 90" covering two sibling models in the same row) - each
    number produces its own claim so a stale reference to just one of them
    is still caught. Rows with a path cell but no line reference are treated
    as existence-only claims (line_start/line_end = None), matching the
    "unverifiable" / existence-check behavior of _verify_claim.

    May produce claims that duplicate ones already found by the inline-prose
    regex in _extract_claims (e.g. when a table cell happens to also satisfy
    the adjacent `` `path` line N `` shape) - this is intentional. The caller
    (validate_work_item_claims) de-dupes by (path, line_start, line_end), so
    an overlapping single-number match collapses harmlessly while additional
    numbers in a comma-separated list (like the "90" in "lines 63, 90") still
    surface as their own claims.
    """
    if not _TABLE_ROW_RE.match(line):
        return []

    path_match = _TABLE_PATH_CELL_RE.search(line)
    if not path_match:
        return []
    path = path_match.group(1)

    ref_match = _TABLE_LINE_REF_RE.search(line)
    if not ref_match:
        return [{
            "path": path,
            "line_start": None,
            "line_end": None,
            "context": line.strip(),
            "section": source_section,
        }]

    # Collect every distinct number mentioned in the line-ref phrase
    # ("lines 63, 90" -> [63, 90]; "lines 16-20" -> range handled as one claim).
    numbers = [int(n) for n in re.findall(r'\d+', ref_match.group(0))]
    if len(numbers) >= 2 and '-' in ref_match.group(0):
        # Range form: one claim spanning start-end
        return [{
            "path": path,
            "line_start": numbers[0],
            "line_end": numbers[-1],
            "context": line.strip(),
            "section": source_section,
        }]

    # Comma-separated or single form: one claim per number
    return [
        {
            "path": path,
            "line_start": n,
            "line_end": n,
            "context": line.strip(),
            "section": source_section,
        }
        for n in numbers
    ]


def _extract_unchecked_tasks(md_text: str) -> list[str]:
    """Extract unchecked task bullets from the Tasks section."""
    tasks_text = _extract_section(md_text, "tasks")
    tasks = []
    for line in tasks_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("- [ ]"):
            tasks.append(stripped[5:].strip())
    return tasks


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def _identifier_tokens(text: str) -> set[str]:
    """Extract meaningful identifier-like tokens from claim context text."""
    tokens = {t for t in _IDENTIFIER_RE.findall(text)}
    return {t for t in tokens if t.lower() not in _STOPWORDS}


def _claim_tokens(claim: dict) -> set[str]:
    """Extract verification-relevant tokens from a claim's context, filtering
    out tokens that are just fragments of the file path (which would never
    appear in the target file's code content).

    This prevents table-row claims like:
        | Default config rules | `cyber-portal/.../foo.js` lines 58-60 |
    from extracting 'cyber', 'portal', 'Default', 'config', 'rules' as
    verification tokens (those will never appear in the JS file).
    """
    all_tokens = _identifier_tokens(claim["context"])
    if not all_tokens:
        return all_tokens

    # Build a set of path-fragment tokens to exclude
    path = claim.get("path", "")
    path_fragments = set()
    for segment in re.split(r'[/\\\-_.]', path):
        if len(segment) >= 4:
            path_fragments.add(segment.lower())
        # Also add camelCase splits
        for part in re.findall(r'[A-Z][a-z]+|[a-z]+', segment):
            if len(part) >= 4:
                path_fragments.add(part.lower())

    # Also exclude common table-row label words
    label_words = {
        "default", "config", "validation", "rules", "location",
        "fields", "model", "serializer", "registration", "payload",
        "submission", "invite", "student", "caregiver", "steps",
        "eligibility", "element", "location", "step",
    }

    filtered = {
        t for t in all_tokens
        if t.lower() not in path_fragments and t.lower() not in label_words
    }
    return filtered
