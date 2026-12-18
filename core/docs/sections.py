"""Raw markdown of one H2 section of a document, for copying a section as written."""

import re

from core.docs.parsing import read_md
from core.docs.safe_path import resolve_doc

FENCE = re.compile(r'^\s*(```|~~~)')
H2 = re.compile(r'^##\s+(.*?)\s*#*\s*$')
INLINE_LINK = re.compile(r'!?\[([^\]]*)\]\([^)]*\)')
MARKUP = re.compile(r'<[^>]+>|[`*_~]')
TRAILING_RULE = re.compile(r'(?:\n\s*(?:---|\*\*\*|___)\s*)+$')


def normalize_title(title: str) -> str:
    """Heading text as the reader shows it: markup and links reduced to text, spaces collapsed, lowercased."""
    plain = MARKUP.sub("", INLINE_LINK.sub(r'\1', title or ""))
    return " ".join(plain.split()).lower()


def split_sections(md_text: str) -> list[tuple[str, str]]:
    """(heading, body) for each `## ` section in order; a `## ` inside a code fence is not a heading."""
    sections, heading, lines, fence = [], None, [], None
    for line in md_text.splitlines():
        mark = FENCE.match(line)
        if mark:
            fence = None if fence == mark.group(1) else (fence or mark.group(1))
        heading_match = None if fence or mark else H2.match(line)
        if heading_match:
            if heading is not None:
                sections.append((heading, "\n".join(lines)))
            heading, lines = heading_match.group(1), []
        elif heading is not None:
            lines.append(line)
    if heading is not None:
        sections.append((heading, "\n".join(lines)))
    return [(title, TRAILING_RULE.sub("", body.rstrip()).strip("\n")) for title, body in sections]


def section_text(md_text: str, title: str, occurrence: int = 0) -> str | None:
    """Body of the matching section (the nth one with that title), without its heading; None when absent."""
    wanted = normalize_title(title)
    matches = [body for heading, body in split_sections(md_text) if normalize_title(heading) == wanted]
    if not isinstance(occurrence, int) or not 0 <= occurrence < len(matches):
        return None
    return matches[occurrence]


def section_markdown(rel_path: str, title: str, occurrence: int = 0) -> dict:
    """The section's raw markdown from a document on disk, or an error entry."""
    rel, full = resolve_doc(rel_path)
    if not isinstance(title, str) or not title.strip():
        return {"error": "no section title"}
    if not full.is_file():
        return {"error": "not found", "path": rel}
    text = section_text(read_md(full, warn=False), title, occurrence)
    if text is None:
        return {"error": "section not found", "path": rel}
    return {"path": rel, "text": text}
