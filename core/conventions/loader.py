"""Parse template files into structured convention data."""

import functools
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from config import DEFAULT_TEMPLATES_FILE

_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_FIELD_RE = re.compile(r"^-\s+([A-Za-z][A-Za-z ]*?):\s*(.*?)\s*$")
_PLACEHOLDER_TITLE_RE = re.compile(r"^[\[{].*[\]}]$")
_OPTIONAL_RE = re.compile(r"\b(optional|omit)\b", re.IGNORECASE)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


class TemplateError(ValueError):
    """A template file is missing or cannot be read."""


@dataclass
class Section:
    title: str
    body: str
    required: bool


@dataclass
class TemplateSpec:
    name: str
    title: str
    fields: dict[str, list[str]] = field(default_factory=dict)
    sections: list[Section] = field(default_factory=list)

    def options(self, field_name: str) -> list[str]:
        """Allowed values of a metadata field, empty when the template does not list any."""
        return list(self.fields.get(field_name, []))

    def required_sections(self) -> list[str]:
        return [s.title.lower() for s in self.sections if s.required]

    def section_titles(self) -> list[str]:
        return [s.title for s in self.sections]


def _intro(body: str) -> str:
    """First paragraph of a section body, ignoring HTML comments."""
    cleaned = _COMMENT_RE.sub("", body).strip()
    return re.split(r"\n\s*\n", cleaned, maxsplit=1)[0] if cleaned else ""


def _options(value: str) -> list[str]:
    """Split a 'A | B | C' value, ignoring one pair of surrounding braces or brackets."""
    value = value.strip()
    if value[:1] in "{[" and value[-1:] in "}]":
        value = value[1:-1].strip()
    if " | " not in value:
        return []
    return [part.strip() for part in value.split(" | ") if part.strip()]


def parse_template(name: str, text: str) -> TemplateSpec:
    """Build a TemplateSpec from template text."""
    lines = text.lstrip("\ufeff").splitlines()
    title = ""
    for line in lines:
        m = _H1_RE.match(line)
        if m:
            title = m.group(1)
            break
    spec = TemplateSpec(name=name, title=title)
    current: tuple[str, list[str]] | None = None
    blocks: list[tuple[str, list[str]]] = []
    for line in lines:
        m = _H2_RE.match(line)
        if m:
            current = (m.group(1), [])
            blocks.append(current)
            continue
        if current is not None:
            current[1].append(line)
            continue
        fm = _FIELD_RE.match(line)
        if fm:
            spec.fields[fm.group(1).strip()] = _options(fm.group(2))
    for heading, body_lines in blocks:
        if _PLACEHOLDER_TITLE_RE.match(heading):
            continue
        body = "\n".join(body_lines).strip()
        spec.sections.append(Section(heading, body, not _OPTIONAL_RE.search(_intro(body))))
    return spec


@functools.lru_cache(maxsize=1)
def default_templates() -> dict[str, str]:
    """Built-in template text by file name, used when the workspace has no file of that name."""
    return json.loads(DEFAULT_TEMPLATES_FILE.read_text(encoding="ascii"))


def load_template(directory: Path, filename: str) -> TemplateSpec:
    """Parse directory/filename, or the built-in template of that name when the file does not exist."""
    path = Path(directory) / filename
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError as exc:
        if filename not in default_templates():
            raise TemplateError(f"template not readable: {path}") from exc
        text = default_templates()[filename]
    except OSError as exc:
        raise TemplateError(f"template not readable: {path}") from exc
    return parse_template(filename, text)
