"""Work item outline generation."""

import re
from core.conventions.registry import load_projects
from core.insight.similar import similar_documents
from core.insight.tag_suggest import suggest_tags


# ---------------------------------------------------------------------------
# outline_work_item
# ---------------------------------------------------------------------------
_BULLET_CHARS = "- \u2022"


def outline_work_item(description: str) -> dict:
    """Generate a structured work item outline from freeform text.

    Extracts keywords, matches against the tag registry and project list,
    and produces suggested title, tags, project, overview, AC stubs, and tasks.

    Args:
        description: Freeform text describing what needs to be built or fixed.

    Returns:
        Structured outline ready for review and refinement before create_document.
    """
    if not description or not description.strip():
        return {"error": "No description provided."}

    # --- Suggest title ---
    # Take first sentence or first 80 chars, title-case it
    first_line = description.strip().split("\n")[0]
    # Cut at first sentence boundary (period followed by space or end)
    sentence_end = re.search(r'\.\s', first_line)
    if sentence_end and sentence_end.start() < 80:
        first_line = first_line[:sentence_end.start()]
    # Strip common prefixes
    for prefix in ("we need to ", "we need ", "i want to ", "i want ", "add ", "implement ", "create ", "build ", "fix "):
        if first_line.lower().startswith(prefix):
            first_line = first_line[len(prefix):]
            break
    # Capitalize and truncate
    suggested_title = first_line[:80].strip().rstrip(".")
    if suggested_title:
        suggested_title = suggested_title[0].upper() + suggested_title[1:]

    # --- Suggest tags ---
    tag_result = suggest_tags(description)
    suggested_tags = [s["tag"] for s in tag_result.get("suggestions", [])[:4]]

    # --- Suggest project ---
    projects = load_projects()
    suggested_project = _infer_project(description, suggested_tags, projects)

    # --- Suggest overview (user story format) ---
    # Try to infer who/what/why
    suggested_overview = _generate_user_story(description)

    # --- Suggest AC stubs ---
    suggested_ac = _generate_ac_stubs(description, suggested_title)

    # --- Suggest tasks ---
    suggested_tasks = _generate_task_stubs(description, suggested_tags)

    # --- Check for similar existing documents ---
    similar = similar_documents(suggested_title, description)
    similar_existing = [
        {"title": s["title"], "path": s["path"], "similarity": s["similarity"]}
        for s in similar.get("similar", [])[:3]
    ]

    return {
        "suggested_title": suggested_title,
        "suggested_tags": suggested_tags,
        "suggested_project": suggested_project,
        "suggested_overview": suggested_overview,
        "suggested_ac": suggested_ac,
        "suggested_tasks": suggested_tasks,
        "similar_existing": similar_existing,
        "description_analyzed": description[:200],
    }


def _infer_project(description: str, tags: list[str], projects: list[str]) -> str:
    """Infer the most likely project from description and tags."""
    desc_lower = description.lower()

    # Direct keyword mapping
    if "portal-cms" in tags or "cms" in desc_lower or "curriculum" in desc_lower or "course" in desc_lower:
        return "Curriculum Management"
    if "range" in tags or "vm" in desc_lower or "instance" in desc_lower or "ec2" in desc_lower:
        return "CYBER Range"
    if "portal" in tags or "educator" in desc_lower or "classroom" in desc_lower:
        return "CYBERPortal Platform"
    if "hypervisor" in tags or "hyperspace" in desc_lower or "mcp" in desc_lower:
        return "General System Development"

    # Default
    return "General System Development"


def _generate_user_story(description: str) -> str:
    """Generate a user story from freeform description."""
    # Simple heuristic: if description is already story-format, use it
    desc_lower = description.lower()
    if "as a" in desc_lower and "i want" in desc_lower:
        return description.strip()

    # Otherwise, construct a generic one
    # Extract the core action from the description
    action = description.strip().split("\n")[0].rstrip(".")
    # Remove common prefixes
    for prefix in ("we need to ", "we need ", "i want to ", "i want ", "should ", "need to "):
        if action.lower().startswith(prefix):
            action = action[len(prefix):]
            break

    return f"As a user, I want {action.lower()}, so that the system better serves its intended purpose."


def _generate_ac_stubs(description: str, title: str) -> dict:
    """Generate acceptance criteria section stubs from description."""
    # Extract potential feature areas from the description
    lines = [l.strip() for l in description.split("\n") if l.strip()]

    # If description has bullet points or multiple sentences, use those
    if len(lines) >= 3:
        return {
            title: [
                line.lstrip(_BULLET_CHARS).strip() for line in lines[:5]
                if len(line.strip()) > 10
            ]
        }

    # Generic stubs based on common patterns
    desc_lower = description.lower()
    criteria = []
    if "api" in desc_lower or "endpoint" in desc_lower:
        criteria.append("API endpoint returns expected response shape")
        criteria.append("Error cases return appropriate HTTP status codes")
    if "ui" in desc_lower or "page" in desc_lower or "component" in desc_lower:
        criteria.append("UI renders correctly on desktop and mobile viewports")
        criteria.append("Loading and error states are handled gracefully")
    if "auth" in desc_lower or "permission" in desc_lower:
        criteria.append("Unauthorized users receive 403 response")
        criteria.append("Permission checks enforce the correct access level")

    if not criteria:
        criteria = [
            "Core functionality works as described",
            "Edge cases are handled gracefully",
            "Changes do not break existing functionality",
        ]

    return {title: criteria}


def _generate_task_stubs(description: str, tags: list[str]) -> list[str]:
    """Generate task stubs based on description and inferred stack."""
    tasks = []
    desc_lower = description.lower()

    # Backend tasks
    if any(t in tags for t in ("django", "api", "database")) or any(
        kw in desc_lower for kw in ("model", "endpoint", "api", "backend", "migration")
    ):
        tasks.append("Add/update Django model and create migration")
        tasks.append("Implement API endpoint/view")
        tasks.append("Add serializer and validation")

    # Frontend tasks
    if any(t in tags for t in ("react", "nextjs", "mantine", "frontend", "ux")) or any(
        kw in desc_lower for kw in ("page", "component", "ui", "frontend", "form")
    ):
        tasks.append("Create/update React component")
        tasks.append("Connect to API and handle loading/error states")
        tasks.append("Add responsive styling")

    # Infrastructure tasks
    if any(t in tags for t in ("terraform", "infrastructure", "aws", "devops")):
        tasks.append("Update Terraform configuration")
        tasks.append("Test in dev environment")

    # Generic if nothing specific matched
    if not tasks:
        tasks = [
            "Investigate current implementation",
            "Implement core changes",
            "Verify changes work end-to-end",
        ]

    return tasks
