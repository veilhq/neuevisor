"""Snippet extraction for catalog entries."""

import re


def _extract_snippet(md_text, max_len=200):
    """Extract a plain-text snippet from markdown, skipping the title and metadata."""
    lines = md_text.splitlines()
    body_lines = []
    past_meta = False
    for line in lines:
        stripped = line.strip()
        # Skip title
        if stripped.startswith("# ") and not body_lines and not past_meta:
            continue
        # Skip metadata lines (- Key: value, Key: value, **Key:** value, frontmatter)
        if not past_meta:
            if re.match(r'^-?\s*\*{0,2}[A-Za-z][A-Za-z_ ]*\*{0,2}\s*:', stripped):
                continue
            if stripped == "" or stripped == "---":
                continue
            past_meta = True
        # Skip headings, blank lines, code fences, HTML, horizontal rules
        if stripped.startswith("#") or stripped.startswith("```") or stripped.startswith("<"):
            continue
        if stripped == "" or stripped == "---":
            continue
        body_lines.append(stripped)
        if len(" ".join(body_lines)) >= max_len:
            break

    snippet = " ".join(body_lines)
    # Strip markdown formatting
    snippet = re.sub(r'\*\*([^*]+)\*\*', r'\1', snippet)  # bold
    snippet = re.sub(r'\*([^*]+)\*', r'\1', snippet)       # italic
    snippet = re.sub(r'`([^`]+)`', r'\1', snippet)         # inline code
    snippet = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', snippet)  # links
    return snippet[:max_len]
