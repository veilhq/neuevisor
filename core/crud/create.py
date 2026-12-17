"""create_document tool."""

import os
from config import WORKSPACE_ROOT
from core.conventions.registry import next_work_id
from core.conventions.rules import VALID_HORIZONS
from core.crud.helpers import generate_slug, resolve_slug_collision, validate_tags, validate_project
from core.workitems.blame import build_location_section
from core.docs.catalog import refresh_single
from core.docs.index_file import regenerate_index_file
from core.crud.templates import apply_work_item_template, apply_idea_template, apply_document_template, apply_adr_template
from core.conventions.rules import WORK_ITEM_KINDS
from core.validate.validation import validate_single
from core.conventions.fill import ensure_required_sections


def create_document(
    type: str,
    title: str,
    tags: list[str],
    description: str = "",
    project: str | None = None,
    doc_type: str = "Professional",
    directory: str | None = None,
    overview: str | None = None,
    design: str | None = None,
    acceptance_criteria: dict | None = None,
    tasks: list[str] | None = None,
    open_questions: list[str] | None = None,
    concept: str | None = None,
    key_questions: list[str] | None = None,
    content: str | None = None,
    related: list[str] | None = None,
    solution_plan: str | None = None,
    number: int | None = None,
    context_text: str | None = None,
    decision: str | None = None,
    rationale: str | None = None,
    consequences: str | None = None,
    problem: str | None = None,
    root_cause: str | None = None,
    fix: str | None = None,
    testing: str | None = None,
    recommendations: str | None = None,
    assignee: str = "Josh Wooten",
    horizon: str = "Backlog",
    kind: str = "story",
    feature: str | None = None,
    location_file: str | None = None,
    location_lines: str | None = None,
    question: str | None = None,
    time_box: str | None = None,
    findings: str | None = None,
) -> dict:
    """Create a new hyperspace document with full convention enforcement."""
    # Validate type
    valid_types = {"work-item", "idea", "document", "adr"}
    if type not in valid_types:
        return {"error": f"Invalid document type '{type}'. Must be one of: {sorted(valid_types)}"}

    # Validate tags
    valid_tags, tag_violations = validate_tags(tags)
    if tag_violations:
        return {
            "error": "Tag validation failed.",
            "violations": tag_violations,
            "valid_tags": valid_tags,
        }

    # Validate project
    if type == "work-item":
        if not project:
            return {"error": "Project is required for work-items."}
        project, proj_error = validate_project(project)
        if proj_error:
            return {"error": proj_error}

    # Validate horizon (work-items only)
    if type == "work-item" and horizon not in VALID_HORIZONS:
        return {"error": f"Invalid horizon '{horizon}'. Must be one of: {', '.join(VALID_HORIZONS)}"}

    # Validate kind and feature (work-items only)
    if type == "work-item":
        kind = (kind or "story").lower()
        if kind not in WORK_ITEM_KINDS:
            return {"error": f"Invalid kind '{kind}'. Must be one of: {', '.join(WORK_ITEM_KINDS)}"}
        feature = (feature or "").strip()
        if not feature:
            return {"error": "Feature is required for work-items: the name of the feature this work item belongs to."}
        if kind == "bug" and not problem:
            return {"error": "Problem is required for bug work-items."}
        if kind == "spike" and not (question and time_box):
            return {"error": "Question and time_box are required for spike work-items."}

    # Generate content based on type
    if type == "work-item":
        if not overview:
            return {"error": "Overview is required for work-items."}
        if feature.lower() not in overview.lower():
            return {"error": f"Overview must say how this work item contributes to the feature '{feature}' (mention it by name)."}
        if not description:
            description = overview[:120] + ("..." if len(overview) > 120 else "")
        work_id = next_work_id()
        md_content = apply_work_item_template(
            title=title, description=description, tags=valid_tags,
            project=project, doc_type=doc_type, overview=overview,
            design=design, acceptance_criteria=acceptance_criteria, tasks=tasks,
            work_id=work_id, open_questions=open_questions, assignee=assignee,
            horizon=horizon, kind=kind, feature=feature,
            problem=problem, root_cause=root_cause, fix=fix, testing=testing,
            location=build_location_section(location_file, location_lines) if kind == "bug" else None,
            question=question, time_box=time_box, findings=findings,
            recommendations=recommendations,
        )
        target_dir = WORKSPACE_ROOT / "work" / "to-do"

    elif type == "idea":
        if not concept:
            return {"error": "Concept is required for ideas."}
        if not description:
            description = concept[:120] + ("..." if len(concept) > 120 else "")
        md_content = apply_idea_template(
            title=title, description=description, tags=valid_tags,
            doc_type=doc_type, concept=concept, key_questions=key_questions,
            related=related, solution_plan=solution_plan, problem=problem,
        )
        target_dir = WORKSPACE_ROOT / "ideas"

    elif type == "document":
        if not content:
            return {"error": "Content is required for type='document'."}
        if not directory:
            return {"error": "Directory is required for type='document' (e.g., 'research/rbac', 'context', 'patterns/django')."}
        if not description:
            description = content[:120] + ("..." if len(content) > 120 else "")
        md_content = apply_document_template(
            title=title, description=description, tags=valid_tags,
            content=content, related=related,
        )
        target_dir = WORKSPACE_ROOT / directory.replace("/", os.sep)

    elif type == "adr":
        if not all([number, context_text, decision, rationale]):
            return {"error": "ADR requires: number, context_text, decision, rationale."}
        md_content = apply_adr_template(
            title=title, tags=valid_tags, number=number,
            context=context_text, decision=decision, rationale=rationale,
            consequences=consequences, related=related,
        )
        topic_dir = directory or "research"
        target_dir = WORKSPACE_ROOT / topic_dir.replace("/", os.sep)

    if type != "document":
        md_content = ensure_required_sections(md_content, kind if type == "work-item" else type)

    # Ensure target directory exists
    target_dir.mkdir(parents=True, exist_ok=True)

    # Generate slug
    slug_title = title if type != "adr" else f"adr-{number}-{title}"
    slug = generate_slug(slug_title)
    slug = resolve_slug_collision(target_dir, slug)

    # Write file
    final_path = target_dir / f"{slug}.md"
    try:
        final_path.write_text(md_content, encoding="utf-8")
    except OSError as e:
        return {"error": f"File write failed: {e}"}

    # Post-write validation - verify the generated document is well-formed
    rel_path = str(final_path.relative_to(WORKSPACE_ROOT)).replace("\\", "/")
    validation_result = validate_single(rel_path)
    if validation_result.get("violations"):
        # Non-fatal: document was created but has issues. Include warnings.
        pass  # Will attach to result below

    # Update index
    refresh_single(rel_path)
    regenerate_index_file()

    result = {
        "success": True,
        "path": rel_path,
        "title": title,
        "slug": slug,
        "tags": valid_tags,
    }
    if type == "work-item":
        result["id"] = work_id
    if validation_result.get("violations"):
        result["warnings"] = validation_result["violations"]
    return result
