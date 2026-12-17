"""Open a document for the reader: rendered body, outline, backlinks, drift and index freshness."""

import html
import re

import config
from core.docs import catalog
from core.docs.backlinks import get_backlinks_for
from core.docs.parsing import read_md
from core.docs.safe_path import resolve_doc
from core.index.readonly import ReadOnlyIndex
from core.service import client
from core.render.cache import RenderCache, content_hash
from core.render.sanitize import sanitize
from core.render.tables import render_markdown
from core.validate.validation import validate_single

ID_PREFIX = "doc-"
HEADER_CLASSES = ("doc-title-row", "doc-header-strip")
HEADER_FIELDS = ("kind", "horizon", "feature", "assignee", "id")
SECTION = re.compile(
    r'<details class="doc-section"(?: open)?( id="[^"]*")?>\s*<summary class="doc-section-summary">'
    r'(?:<i[^>]*></i>)?(.*?)</summary>\s*<div class="doc-section-content">')
SECTION_END = re.compile(r'(?:\s*<hr>)?\s*</div>\s*</details>')
OUTLINE_ITEM = re.compile(r'<section data-h="\d+" id="([^"]*)"><h2>(.*?)</h2>|<h3 id="([^"]*)">(.*?)</h3>', re.S)
LEADING_PARAGRAPH = re.compile(r'^\s*(?:<hr>\s*)*<p>(.*?)</p>', re.S)
DOC_LINK = re.compile(r'href="/([^"#]+)/index\.html(#[^"]*)?"')
TAG = re.compile(r'<[^>]+>')
RELATED_TIMEOUT = 2.5  # seconds; a slow index service must not stall opening a document

_cache = RenderCache()


def header_fields(md_text: str) -> dict:
    """Metadata lines such as Kind and Horizon from the top of a document."""
    found = {}
    for line in md_text.splitlines()[:30]:
        match = re.match(r'\s*-\s*([A-Za-z ]+?)\s*:\s*(.+?)\s*$', line)
        if match and match.group(1).lower() in HEADER_FIELDS:
            found.setdefault(match.group(1).lower(), match.group(2))
    return found


def _sections(markup: str) -> str:
    count = iter(range(10_000))
    markup = SECTION.sub(lambda m: f'<section data-h="{next(count)}"{m.group(1) or ""}><h2>{m.group(2)}</h2>', markup)
    return SECTION_END.sub("</section>", markup).replace("</details></div>", "</section>")


def _outline(markup: str) -> list[dict]:
    """Section titles (level 2) and their H3 headings (level 3), in body order."""
    items = []
    for m in OUTLINE_ITEM.finditer(markup):
        if m.group(1):
            items.append({"id": m.group(1), "title": TAG.sub("", m.group(2)), "level": 2})
        else:
            items.append({"id": m.group(3), "title": TAG.sub("", m.group(4)), "level": 3})
    return items


def render_body(rel_path: str, md_text: str, description: str = "") -> dict:
    """Render markdown to sanitized reader markup plus its outline; cached by content hash."""
    def build():
        raw, _toc = render_markdown(md_text, rel_path)
        clean = sanitize(raw, ID_PREFIX, HEADER_CLASSES)
        clean = clean.strip()
        match = LEADING_PARAGRAPH.match(clean)
        if match and description and TAG.sub("", html.unescape(match.group(1))).strip() == description.strip():
            clean = clean[match.end():]
        clean = re.sub(r'^\s*(?:<hr>\s*)+', "", clean)
        clean = DOC_LINK.sub(lambda m: f'href="#" data-doc="{m.group(1)}.md{m.group(2) or ""}"', clean)
        clean = _sections(clean)
        return {"html": clean, "outline": _outline(clean)}

    return _cache.get_or_render(rel_path, md_text, build)


def drift_of(rel_path: str) -> dict:
    """Structure violations against the document template: the drift readout."""
    result = validate_single(rel_path)
    items = [v for v in result.get("violations", []) if v["rule"].startswith("structure-")]
    return {"count": len(items), "items": [{"rule": v["rule"], "message": v["message"]} for v in items[:8]]}


def freshness_of(rel_path: str, text_hash: str) -> dict:
    """Whether the search index holds the current text of this document."""
    reader = ReadOnlyIndex(config.INDEX_DB_FILE)
    try:
        state = reader.document_state(rel_path)
    finally:
        reader.close()
    if state is None:
        return {"state": "missing", "indexed_at": None}
    return {"state": "current" if state["content_hash"] == text_hash else "behind", "indexed_at": state["indexed_at"]}


def open_document(rel_path: str) -> dict:
    """Everything the reader shows for one document, or an error entry when it cannot be read."""
    rel, full = resolve_doc(rel_path)
    if not full.is_file():
        return {"error": "not found", "path": rel}
    text = read_md(full, warn=False)
    entry = catalog.entry_for(rel) or catalog.entry_from_text(full.relative_to(config.WORKSPACE_ROOT.resolve()), text) or {}
    entry = {**entry, "path": rel, "title": entry.get("title") or full.stem}
    body = render_body(rel, text, entry.get("description") or "")
    backlinks = []
    for source in sorted(get_backlinks_for(rel)):
        other = catalog.entry_for(source)
        if other:
            backlinks.append(_summary(other))
    return {"path": rel, "entry": _summary(entry), "fields": header_fields(text), "html": body["html"],
            "outline": body["outline"], "backlinks": backlinks, "drift": drift_of(rel),
            "freshness": freshness_of(rel, content_hash(text))}


def _summary(entry: dict) -> dict:
    keys = ("path", "title", "description", "type", "tags", "created", "updated", "status", "project", "work_id",
            "doc_type", "directory")
    return {k: entry.get(k) for k in keys}


def list_documents() -> list[dict]:
    """Catalog metadata for browse, newest first."""
    entries = [_summary(e) for e in catalog.all_entries()]
    entries.sort(key=lambda e: e.get("updated") or e.get("created") or "", reverse=True)
    return entries


def related_documents(rel_path: str, top_k: int = 4, timeout: float = RELATED_TIMEOUT) -> dict:
    """Related documents with their metadata, from the index service; empty when it is unreachable."""
    try:
        found = client.related(rel_path, top_k, timeout=timeout)
    except (OSError, ValueError, KeyError, client.ServiceError):
        return {"mode": "offline", "items": []}
    items = []
    for hit in found.get("hits", []):
        entry = catalog.entry_for(hit["path"])
        if entry:
            items.append({**_summary(entry), "score": hit.get("score", 0.0)})
    return {"mode": found.get("mode", "keyword"), "items": items}
