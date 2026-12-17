"""update_document and move_work_item tools."""

import os
import re
import time
from datetime import datetime
from config import WORKSPACE_ROOT
from core.docs.parsing import _extract_status_from_text, read_md
from core.conventions.registry import normalize_work_id
from core.conventions.rules import VALID_HORIZONS
from core.crud.helpers import validate_tags, validate_project, validate_status_transition, rewrite_backlinks
from core.docs.catalog import refresh_single, remove_from_index
from core.docs.index_file import regenerate_index_file
from core.validate.validation import validate_single


def update_document(
    path: str,
    status: str | None = None,
    tags: list[str] | None = None,
    project: str | None = None,
    doc_type: str | None = None,
    assignee: str | None = None,
    horizon: str | None = None,
) -> dict:
    """Update metadata fields on an existing document."""
    full_path = WORKSPACE_ROOT / path.replace("/", os.sep)
    if not full_path.exists():
        return {"error": f"File not found: {path}"}

    md_text = read_md(full_path)
    lines = md_text.splitlines()
    updated_fields = []
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")

    # Validate status transition
    if status:
        current_status = _extract_status_from_text(md_text)
        error = validate_status_transition(current_status, status)
        if error:
            return {"error": error}
        # Block setting Complete via update_document for work items - 
        # callers must use move_work_item() which also relocates the file.
        if status == "Complete" and "work/" in path:
            return {
                "error": "Cannot set status to 'Complete' via update_document for work items. "
                         "Use move_work_item(slug) instead, which moves the file to done/."
            }

    # Validate tags
    if tags is not None:
        valid_tags, tag_violations = validate_tags(tags)
        if tag_violations:
            return {"error": "Tag validation failed.", "violations": tag_violations}

    # Validate project
    if project:
        project, proj_error = validate_project(project)
        if proj_error:
            return {"error": proj_error}

    # Validate horizon
    if horizon is not None and horizon not in VALID_HORIZONS:
        return {"error": f"Invalid horizon '{horizon}'. Must be one of: {', '.join(VALID_HORIZONS)}"}

    # Apply updates line by line
    updated_line = False
    new_lines = []
    for i, line in enumerate(lines):
        stripped = line.strip().lstrip("- ")

        if status and re.match(r'Status\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Status: {status}")
            updated_fields.append(f"status: {status}")
            continue

        if tags is not None and re.match(r'Tags\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Tags: {', '.join(valid_tags)}")
            updated_fields.append(f"tags: {', '.join(valid_tags)}")
            continue

        if project and re.match(r'Project\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Project: {project}")
            updated_fields.append(f"project: {project}")
            continue

        if doc_type and re.match(r'Type\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Type: {doc_type}")
            updated_fields.append(f"doc_type: {doc_type}")
            continue

        if assignee is not None and re.match(r'Assignee\s*:', stripped, re.IGNORECASE):
            if assignee:
                new_lines.append(f"- Assignee: {assignee}")
            # If assignee is empty string, skip the line (removes the field)
            updated_fields.append(f"assignee: {assignee or '(cleared)'}")
            continue

        if horizon is not None and re.match(r'Horizon\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Horizon: {horizon}")
            updated_fields.append(f"horizon: {horizon}")
            continue

        if re.match(r'(?:Last\s+)?Updated\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Updated: {now}")
            updated_line = True
            continue

        new_lines.append(line)

    # If no Updated line found, insert after Created
    if not updated_line:
        for i, line in enumerate(new_lines):
            if re.match(r'^- Created:', line.strip(), re.IGNORECASE):
                new_lines.insert(i + 1, f"- Updated: {now}")
                break

    # If assignee was requested but no existing Assignee line was found, insert after Project
    if assignee and f"assignee: {assignee}" not in " ".join(updated_fields):
        for i, line in enumerate(new_lines):
            if re.match(r'^- Project:', line.strip(), re.IGNORECASE):
                new_lines.insert(i + 1, f"- Assignee: {assignee}")
                updated_fields.append(f"assignee: {assignee}")
                break

    # If horizon was requested but no existing Horizon line was found, insert after Assignee (or Project)
    if horizon is not None and f"horizon: {horizon}" not in " ".join(updated_fields):
        inserted = False
        for i, line in enumerate(new_lines):
            if re.match(r'^- Assignee:', line.strip(), re.IGNORECASE):
                new_lines.insert(i + 1, f"- Horizon: {horizon}")
                updated_fields.append(f"horizon: {horizon}")
                inserted = True
                break
        if not inserted:
            for i, line in enumerate(new_lines):
                if re.match(r'^- Project:', line.strip(), re.IGNORECASE):
                    new_lines.insert(i + 1, f"- Horizon: {horizon}")
                    updated_fields.append(f"horizon: {horizon}")
                    break

    # Write back
    final_content = "\n".join(new_lines)
    if not final_content.endswith("\n"):
        final_content += "\n"
    full_path.write_text(final_content, encoding="utf-8")

    # Post-write validation - verify the updated document is still well-formed
    validation_result = validate_single(path)
    if validation_result.get("violations"):
        # Non-fatal: update applied but document has issues. Include warnings.
        pass  # Will attach to result below

    # Refresh index
    refresh_single(path)
    regenerate_index_file()

    result = {
        "success": True,
        "path": path,
        "updated_fields": updated_fields,
        "updated_timestamp": now,
    }
    if validation_result.get("violations"):
        result["warnings"] = validation_result["violations"]
    return result


def move_work_item(slug: str) -> dict:
    """Move a work item from to-do to done (mark as complete)."""
    # Support WI-N ID format (case/dash-insensitive) - resolve to slug
    norm_id = normalize_work_id(slug)
    if norm_id:
        from core.docs.catalog import get_index_lock, _index
        with get_index_lock():
            match = _index.get_by_work_id(norm_id)
        if not match:
            return {"error": f"No work item found with ID '{slug}'."}
        # Extract slug from path (e.g., "work/to-do/my-item.md" -> "my-item")
        from pathlib import PurePosixPath
        slug = PurePosixPath(match["path"]).stem

    source_path = WORKSPACE_ROOT / "work" / "to-do" / f"{slug}.md"
    if not source_path.exists():
        return {"error": f"Work item not found: work/to-do/{slug}.md"}

    dest_dir = WORKSPACE_ROOT / "work" / "done"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / f"{slug}.md"

    if dest_path.exists():
        return {"error": f"Destination already exists: work/done/{slug}.md"}

    # Read and update metadata
    md_text = read_md(source_path)
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    lines = md_text.splitlines()
    new_lines = []
    for line in lines:
        stripped = line.strip().lstrip("- ")
        if re.match(r'Status\s*:', stripped, re.IGNORECASE):
            new_lines.append("- Status: Complete")
        elif re.match(r'(?:Last\s+)?Updated\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Updated: {now}")
        else:
            new_lines.append(line)

    # Write to destination
    try:
        dest_content = "\n".join(new_lines)
        if not dest_content.endswith("\n"):
            dest_content += "\n"
        dest_path.write_text(dest_content, encoding="utf-8")
    except OSError as e:
        return {"error": f"Failed to write destination: {e}"}

    # Update backlinks
    old_rel = f"work/to-do/{slug}.md"
    new_rel = f"work/done/{slug}.md"
    updated_backlinks = rewrite_backlinks(old_rel, new_rel)

    # Delete source - retry on Windows file-locking errors from concurrent builds
    deleted = False
    for attempt in range(5):
        try:
            source_path.unlink()
            deleted = True
            break
        except PermissionError:
            # File likely locked by background build thread; wait and retry
            time.sleep(0.2 * (attempt + 1))
        except OSError:
            break

    if not deleted and source_path.exists():
        # Non-fatal: destination is already written correctly.
        # Log the issue but don't fail the operation.
        pass

    # Update index
    remove_from_index(old_rel)
    refresh_single(new_rel)
    regenerate_index_file()

    return {
        "success": True,
        "old_path": old_rel,
        "new_path": new_rel,
        "updated_backlinks": updated_backlinks,
        "source_deleted": deleted,
    }
