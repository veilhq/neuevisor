"""Create a document from a title alone, filling the template fields with registry defaults."""

from core.conventions.registry import load_projects, load_tags
from core.crud.create import create_document
from core.docs.sync import sync

KINDS = ("work-item", "idea", "research")


def _starter_tags() -> list[str]:
    names = sorted(load_tags())
    return names[:1]


def create_from_title(kind: str, title: str) -> dict:
    """Build a work item, idea or research document from a title and open it by path."""
    title = (title or "").strip() if isinstance(title, str) else ""
    if kind not in KINDS:
        return {"error": f"unknown kind: {kind}"}
    if not title or len(title) > 120:
        return {"error": "a title of 1 to 120 characters is required"}
    tags = _starter_tags()
    if kind == "work-item":
        projects = load_projects()
        result = create_document(
            "work-item", title, tags, project=projects[0] if projects else None, feature=title,
            overview=f"As the owner, I want {title}, so that the {title} feature is delivered.")
    elif kind == "idea":
        result = create_document("idea", title, tags, concept=title)
    else:
        result = create_document("document", title, tags, directory="research", content=f"## Overview\n\nNotes on {title}.")
    if result.get("success"):
        sync([result["path"]])
    return result
