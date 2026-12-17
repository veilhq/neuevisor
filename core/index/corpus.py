"""Corpus inclusion policy, document typing and section splitting."""

import hashlib
import re
from config import WORKSPACE_ROOT


# ---------------------------------------------------------------------------
# Corpus inclusion policy
# ---------------------------------------------------------------------------
# Deliberately independent of site_utils.SKIP_DIRS: the site build excludes
# `.kb/` from publication, but the RAG indexes it. Retrieval scope and
# publication scope are separate concerns.

INCLUDE_PREFIXES = (
    "work/",
    "research/",
    "context/",
    "ideas/",
    "patterns/",
    "analysis/",
    "goals/",
    "notes/",
    "reference/",
    ".external/",
    ".scratch/",
    ".kb/",
)


EXCLUDE_DIR_PARTS = {
    "templates",
    "prototypes",
    "__pycache__",
    "site",
    "learn",
    ".hypervisor",
    ".hyperagent",
    ".hyperkit",
    ".hypereye",
    ".hyperbridge",
    ".events",
    ".logs",
}


EXCLUDE_FILENAMES = {"_index.md", "_meta.md", "_conventions.md", "_readme.md"}


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def collect_rag_files() -> list[str]:
    """Walk hyperspace and return relative POSIX paths eligible for indexing."""
    results = []
    for path in sorted(WORKSPACE_ROOT.rglob("*.md")):
        rel = path.relative_to(WORKSPACE_ROOT)
        rel_str = str(rel).replace("\\", "/")

        if path.name in EXCLUDE_FILENAMES:
            continue
        if any(part in EXCLUDE_DIR_PARTS for part in rel.parts[:-1]):
            continue
        if not rel_str.startswith(INCLUDE_PREFIXES):
            continue
        results.append(rel_str)
    return results


def is_indexable(rel_path: str) -> bool:
    """Whether a relative path falls inside the RAG corpus."""
    rel_str = rel_path.replace("\\", "/")
    if not rel_str.endswith(".md"):
        return False
    parts = rel_str.split("/")
    if parts[-1] in EXCLUDE_FILENAMES:
        return False
    if any(part in EXCLUDE_DIR_PARTS for part in parts[:-1]):
        return False
    return rel_str.startswith(INCLUDE_PREFIXES)


def _source_type_for(rel_path: str) -> str:
    """'kb' for agent knowledge-bank entries, 'doc' for authored hyperspace docs."""
    return "kb" if rel_path.replace("\\", "/").startswith(".kb/") else "doc"


def _infer_doc_type(rel_path: str) -> str:
    """Infer document type from path. Mirrors hv_mcp.index._infer_doc_type."""
    parts = rel_path.replace("\\", "/").split("/")
    head = parts[0]
    if head == "work":
        return "work-item"
    if head == "ideas":
        return "idea"
    if head == "research":
        return "research"
    if head == "context":
        return "context"
    if head == "patterns":
        return "pattern"
    if head == "analysis":
        return "analysis"
    if head == "notes":
        return "note"
    if head == "goals":
        return "goal"
    if head == "reference":
        return "reference"
    if head == ".external":
        return "external"
    if head == ".kb":
        return "kb"
    return "document"


def _extract_project(md_text: str) -> str | None:
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r"Project\s*:\s*(.+)", stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _extract_work_id(md_text: str) -> str | None:
    """Extract the `- ID: WI-N` metadata value."""
    for line in md_text.splitlines()[:30]:
        stripped = line.strip().lstrip("- ")
        m = re.match(r"ID\s*:\s*(WI-\d+)", stripped, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


# Metadata keys that appear as `- Key: value` in document headers. These are
# stored as structured filters, not embedded as searchable prose (decision #9).
_METADATA_LINE_RE = re.compile(
    r"^-\s*(created|updated|date|tags|technologies|id|type|status|project|related|"
    r"severity|affected|idea doc|external story|source|confidence|version|captured|"
    r"pr author|pr created|pr link)\s*:",
    re.IGNORECASE,
)


def strip_metadata_block(md_text: str) -> str:
    """Remove header metadata lines and separators, preserving prose.

    The H1 title and the one-line description survive - they carry meaning.
    Only the `- Key: value` metadata rows and the horizontal rule that closes
    the header block are removed.
    """
    lines = md_text.splitlines()
    out = []
    in_body = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            in_body = True
        if not in_body:
            if _METADATA_LINE_RE.match(stripped):
                continue
            if stripped in ("---", "***", "___"):
                continue
        out.append(line)
    return "\n".join(out).strip()


def split_h2_sections(body: str) -> list[tuple[str | None, str]]:
    """Split markdown into (heading, text) pairs on `## ` boundaries.

    Content before the first `## ` is returned with heading None. Fenced code
    blocks are respected so a `## ` inside a code fence is not treated as a
    heading.
    """
    sections: list[tuple[str | None, str]] = []
    current_heading: str | None = None
    current: list[str] = []
    in_fence = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            current.append(line)
            continue
        if not in_fence and stripped.startswith("## "):
            text = "\n".join(current).strip()
            if text or current_heading is not None:
                sections.append((current_heading, text))
            current_heading = stripped[3:].strip()
            current = []
            continue
        current.append(line)

    text = "\n".join(current).strip()
    if text or current_heading is not None:
        sections.append((current_heading, text))

    return [(h, t) for h, t in sections if t.strip() or h]
