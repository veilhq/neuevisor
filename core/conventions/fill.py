"""Make a rendered document carry every section its template requires."""

import re

from core.conventions.rules import required_for

PLACEHOLDER = "Not yet written."


def ensure_required_sections(text: str, kind_or_type: str) -> str:
    """Append a placeholder section for each required template section the text lacks."""
    present = {m.group(1).strip().lower() for m in re.finditer(r"^##\s+(.+?)\s*$", text, re.MULTILINE)}
    out = text.rstrip("\n")
    for title in required_for(kind_or_type):
        if title.lower() not in present:
            out += f"\n\n---\n\n## {title}\n\n{PLACEHOLDER}"
    return out + "\n"
