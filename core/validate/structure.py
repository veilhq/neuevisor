"""Structural helpers for document validation."""

import re


def _detect_doc_type(rel_path: str) -> str | None:
    """Infer document type from its path within hyperspace."""
    parts = rel_path.replace("\\", "/").split("/")
    if not parts:
        return None
    top = parts[0]
    if top == "ideas":
        return "idea"
    elif top == "work":
        return "work-item"
    # ADRs are typically named adr-*.md in research/
    if any(p.startswith("adr-") for p in parts):
        return "adr"
    return None


def _extract_h2_sections(md_text: str) -> list[str]:
    """Extract normalized H2 heading text from markdown content."""
    sections = []
    for line in md_text.splitlines():
        m = re.match(r'^##\s+(.+)', line.strip())
        if m:
            sections.append(m.group(1).strip().lower())
    return sections


def _find_empty_sections(lines: list[str]) -> list[tuple[str, int]]:
    """Find H2 sections that have no meaningful content beneath them.

    Returns a list of (section_name, line_number) tuples for empty sections.
    A section is considered empty if there is no non-blank, non-heading content
    between its H2 heading and the next H2/H1 heading (or end of file).
    """
    # Sections that are commonly left empty intentionally (populated later).
    EXEMPT_SECTIONS = {"related"}

    empty = []
    i = 0
    while i < len(lines):
        m = re.match(r'^##\s+(.+)', lines[i].strip())
        if m:
            section_name = m.group(1).strip()
            section_line = i + 1  # 1-indexed
            # Skip exempt sections
            if section_name.lower() in EXEMPT_SECTIONS:
                i += 1
                continue
            # Scan forward for content
            j = i + 1
            has_content = False
            while j < len(lines):
                stripped = lines[j].strip()
                # Stop at next H1 or H2
                if re.match(r'^#{1,2}\s+', stripped):
                    break
                # Horizontal rules and blank lines don't count as content
                if stripped and stripped != "---":
                    has_content = True
                    break
                j += 1
            if not has_content:
                empty.append((section_name, section_line))
        i += 1
    return empty
