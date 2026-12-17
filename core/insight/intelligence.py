"""suggest_next_action and context_for_work_item."""

from pathlib import Path
from config import WORKSPACE_ROOT
from core.docs.parsing import read_md
from core.docs.backlinks import get_backlinks_for, get_outlinks_for
from core.conventions.registry import normalize_work_id
from core.docs.dates import days_since, best_activity_date
from core.docs.catalog import get_index_lock
from core.insight.brief import RELATED_TAG_THRESHOLD, STALE_IN_PROGRESS_DAYS, _count_tasks, _get_entry, _read_file_content
from core.insight.brief import _get_index_snapshot


# ---------------------------------------------------------------------------
# suggest_next_action
# ---------------------------------------------------------------------------

def suggest_next_action() -> dict:
    """Analyze the work landscape and return prioritized action suggestions.

    Heuristics:
    - Work items with all tasks checked but still In Progress -> "ready to complete"
    - Items In Progress for 7+ days with no tasks checked -> "may be blocked"
    - Ideas with 3+ related research docs -> "ready to promote"
    - Planned items with related research already done -> "ready to start"

    Returns:
        Prioritized list of suggested actions with reasoning.
    """
    entries = _get_index_snapshot()
    suggestions: list[dict] = []

    work_items = [e for e in entries if e.get("type") == "work-item"]
    ideas = [e for e in entries if e.get("type") == "idea"]

    # --- Ready to complete: all tasks done but status still In Progress ---
    for entry in work_items:
        if entry.get("status") != "In Progress":
            continue
        content = _read_file_content(entry["path"])
        if not content:
            continue
        total, completed = _count_tasks(content)
        if total > 0 and completed == total:
            suggestions.append({
                "priority": 1,
                "action": "complete",
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "reason": f"All {total} tasks are checked. Ready to move to done/.",
                "command": f"move_work_item(slug='{Path(entry['path']).stem}')",
            })

    # --- May be blocked: In Progress 7+ days with no progress ---
    for entry in work_items:
        if entry.get("status") != "In Progress":
            continue
        activity = best_activity_date(entry)
        age = days_since(activity)
        if age is None or age < STALE_IN_PROGRESS_DAYS:
            continue
        content = _read_file_content(entry["path"])
        if not content:
            continue
        total, completed = _count_tasks(content)
        if total > 0 and completed == 0:
            suggestions.append({
                "priority": 2,
                "action": "review_blocked",
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "reason": f"In Progress for {age} days with 0/{total} tasks completed. May be blocked or forgotten.",
            })

    # --- Stale In Progress: untouched but has some progress ---
    for entry in work_items:
        if entry.get("status") != "In Progress":
            continue
        activity = best_activity_date(entry)
        age = days_since(activity)
        if age is None or age < STALE_IN_PROGRESS_DAYS:
            continue
        content = _read_file_content(entry["path"])
        if not content:
            continue
        total, completed = _count_tasks(content)
        # Already caught by "may be blocked" if completed == 0
        # Already caught by "ready to complete" if completed == total
        if total > 0 and 0 < completed < total:
            suggestions.append({
                "priority": 3,
                "action": "resume",
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "reason": f"In Progress for {age} days with {completed}/{total} tasks done. Consider resuming.",
            })

    # --- Ideas ready to promote: idea has 3+ related research docs by tags ---
    for idea in ideas:
        idea_tags = set(idea.get("tags", []))
        if len(idea_tags) < 1:
            continue
        related_research = [
            e for e in entries
            if e.get("type") == "research"
            and len(idea_tags & set(e.get("tags", []))) >= RELATED_TAG_THRESHOLD
        ]
        if len(related_research) >= 3:
            suggestions.append({
                "priority": 4,
                "action": "promote_idea",
                "title": idea.get("title", ""),
                "path": idea.get("path", ""),
                "reason": f"Has {len(related_research)} related research docs. Consider promoting to a work item.",
                "related_research": [r.get("title", "") for r in related_research[:5]],
            })

    # --- Planned items with related research (ready to start) ---
    for entry in work_items:
        if entry.get("status") != "Planned":
            continue
        entry_tags = set(entry.get("tags", []))
        if len(entry_tags) < 1:
            continue
        related_research = [
            e for e in entries
            if e.get("type") == "research"
            and len(entry_tags & set(e.get("tags", []))) >= RELATED_TAG_THRESHOLD
        ]
        if len(related_research) >= 2:
            suggestions.append({
                "priority": 5,
                "action": "start_work",
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "reason": f"Planned item with {len(related_research)} related research docs already done. Ready to begin.",
            })

    # Sort by priority (lower = more urgent)
    suggestions.sort(key=lambda x: x["priority"])

    return {
        "suggestions": suggestions,
        "total": len(suggestions),
        "summary": {
            "ready_to_complete": len([s for s in suggestions if s["action"] == "complete"]),
            "possibly_blocked": len([s for s in suggestions if s["action"] == "review_blocked"]),
            "ready_to_resume": len([s for s in suggestions if s["action"] == "resume"]),
            "promotable_ideas": len([s for s in suggestions if s["action"] == "promote_idea"]),
            "ready_to_start": len([s for s in suggestions if s["action"] == "start_work"]),
        },
    }


# ---------------------------------------------------------------------------
# context_for_work_item
# ---------------------------------------------------------------------------

def context_for_work_item(slug: str) -> dict:
    """Get a work item plus all linked and related documents as a structured package.

    Traverses the backlink graph and tag relationships to deliver full context
    in one call - replacing 5-8 file reads.

    Args:
        slug: The filename (without .md) of the work item, OR a work item ID (e.g., 'WI-N').
              Searches both to-do/ and done/.

    Returns:
        Work item content, linked docs, backlinks, and related-by-tags documents.
    """
    entries = _get_index_snapshot()

    # Check if slug is actually a work item ID (WI-N format, dash/case optional)
    target_path = None
    target_entry = None
    norm_id = normalize_work_id(slug)
    if norm_id:
        from core.docs.catalog import _index
        with get_index_lock():
            target_entry = _index.get_by_work_id(norm_id)
        if target_entry:
            target_path = target_entry["path"]
        if not target_entry:
            # Fallback: scan work files on disk (handles empty index / startup race)
            import re
            for subdir in ("work/to-do", "work/done"):
                dir_path = WORKSPACE_ROOT / subdir.replace("/", "\\")
                if not dir_path.is_dir():
                    continue
                for md_file in dir_path.glob("*.md"):
                    try:
                        text = read_md(md_file)
                    except (OSError, UnicodeDecodeError):
                        continue
                    for line in text.splitlines()[:30]:
                        stripped = line.strip().lstrip("- ")
                        m = re.match(r'ID\s*:\s*(WI-\d+)', stripped, re.IGNORECASE)
                        if m and m.group(1).upper() == norm_id.upper():
                            rel = f"{subdir}/{md_file.name}"
                            target_path = rel
                            # Build a minimal entry for context assembly
                            from core.docs.catalog import _build_index_entry
                            target_entry = _build_index_entry(Path(rel))
                            break
                    if target_entry:
                        break
                if target_entry:
                    break
        if not target_entry:
            return {"error": f"No work item found with ID '{slug}'."}
    else:
        # Find by slug (filename without .md)
        for candidate_dir in ("work/to-do", "work/done"):
            candidate = f"{candidate_dir}/{slug}.md"
            match = _get_entry(candidate)
            if match:
                target_path = candidate
                target_entry = match
                break

        if not target_entry:
            return {"error": f"Work item '{slug}' not found in work/to-do/ or work/done/."}

    # Read full content
    content = _read_file_content(target_path)
    total_tasks, completed_tasks = (0, 0)
    if content:
        total_tasks, completed_tasks = _count_tasks(content)

    # --- Outlinks: docs this work item links TO ---
    outlinks = get_outlinks_for(target_path)
    linked_docs: list[dict] = []
    for link_path in sorted(outlinks):
        linked_entry = _get_entry(link_path)
        if linked_entry:
            linked_docs.append({
                "path": link_path,
                "title": linked_entry.get("title", ""),
                "type": linked_entry.get("type", "document"),
                "tags": linked_entry.get("tags", []),
                "snippet": linked_entry.get("snippet", ""),
            })

    # --- Backlinks: docs that link TO this work item ---
    backlinks_set = get_backlinks_for(target_path)
    backlinks: list[dict] = []
    for bl_path in sorted(backlinks_set):
        bl_entry = _get_entry(bl_path)
        if bl_entry:
            backlinks.append({
                "path": bl_path,
                "title": bl_entry.get("title", ""),
                "type": bl_entry.get("type", "document"),
                "snippet": bl_entry.get("snippet", ""),
            })

    # --- Related by tags: docs sharing 2+ tags (excluding already-linked) ---
    target_tags = set(target_entry.get("tags", []))
    already_linked = outlinks | backlinks_set | {target_path}
    related_by_tags: list[dict] = []

    if len(target_tags) >= RELATED_TAG_THRESHOLD:
        for entry in entries:
            if entry.get("path") in already_linked:
                continue
            entry_tags = set(entry.get("tags", []))
            shared = target_tags & entry_tags
            if len(shared) >= RELATED_TAG_THRESHOLD:
                related_by_tags.append({
                    "path": entry.get("path", ""),
                    "title": entry.get("title", ""),
                    "type": entry.get("type", "document"),
                    "shared_tags": sorted(shared),
                    "snippet": entry.get("snippet", ""),
                })
        # Sort by number of shared tags (most overlap first)
        related_by_tags.sort(key=lambda x: len(x["shared_tags"]), reverse=True)
        related_by_tags = related_by_tags[:10]  # Cap

    return {
        "work_item": {
            "path": target_path,
            "title": target_entry.get("title", ""),
            "description": target_entry.get("description", ""),
            "status": target_entry.get("status"),
            "project": target_entry.get("project"),
            "tags": target_entry.get("tags", []),
            "created": target_entry.get("created"),
            "updated": target_entry.get("updated"),
            "tasks_total": total_tasks,
            "tasks_completed": completed_tasks,
            "content": content,
        },
        "linked_docs": linked_docs,
        "backlinks": backlinks,
        "related_by_tags": related_by_tags,
        "stats": {
            "outlinks": len(linked_docs),
            "backlinks": len(backlinks),
            "related": len(related_by_tags),
        },
    }
