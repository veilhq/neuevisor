"""Session brief and shared helpers."""

from datetime import datetime, timedelta
from config import WORKSPACE_ROOT
from core.docs.parsing import read_md
from core.docs.dates import parse_date, days_since, best_activity_date
from core.docs.catalog import get_index_lock


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Minimum shared tags to consider documents "related"
RELATED_TAG_THRESHOLD = 2


# Days thresholds for staleness heuristics
STALE_IN_PROGRESS_DAYS = 7


RECENT_COMPLETION_DAYS = 14


RECENT_DECISION_DAYS = 14


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_index_snapshot() -> list[dict]:
    """Thread-safe snapshot of the in-memory index."""
    from core.docs.catalog import _index
    with get_index_lock():
        return list(_index)


def _get_entry(path: str) -> dict | None:
    """Thread-safe lookup of one index entry by relative path."""
    from core.docs.catalog import _index
    with get_index_lock():
        return _index.get(path)


def _read_file_content(rel_path: str) -> str | None:
    """Read a hyperspace file's content by relative path."""
    full = WORKSPACE_ROOT / rel_path.replace("/", "\\")
    if not full.exists():
        return None
    try:
        return read_md(full)
    except (OSError, UnicodeDecodeError):
        return None


def _count_tasks(content: str) -> tuple[int, int]:
    """Count total and completed tasks (checkboxes) in markdown content.

    Returns:
        (total_tasks, completed_tasks)
    """
    total = 0
    completed = 0
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("- [x]") or stripped.startswith("- [X]"):
            total += 1
            completed += 1
        elif stripped.startswith("- [ ]"):
            total += 1
    return total, completed


def _humanize_age(date_str: str | None) -> str:
    """Convert a date string to a human-friendly relative age."""
    age = days_since(date_str)
    if age is None:
        return "unknown"
    if age == 0:
        return "today"
    if age == 1:
        return "yesterday"
    if age < 7:
        return f"{age} days ago"
    if age < 30:
        weeks = age // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    months = age // 30
    return f"{months} month{'s' if months > 1 else ''} ago"


def _entry_summary(entry: dict, extras: dict | None = None) -> dict:
    """Build a compact summary dict from an index entry."""
    summary = {
        "title": entry.get("title", ""),
        "path": entry.get("path", ""),
        "status": entry.get("status"),
        "tags": entry.get("tags", []),
        "project": entry.get("project"),
    }
    if extras:
        summary.update(extras)
    return summary


# ---------------------------------------------------------------------------
# session_brief
# ---------------------------------------------------------------------------

def session_brief(project: str | None = None) -> dict:
    """Return a curated session context summary.

    Provides active work, recent decisions/research, stale items, and
    recent completions - everything needed to start a productive session.

    Args:
        project: Filter to a specific project (optional). If None, returns cross-project view.

    Returns:
        Structured summary with active_work, recent_activity, stale_items, recent_completions.
    """
    entries = _get_index_snapshot()

    # Apply project filter if specified
    if project:
        entries = [e for e in entries if e.get("project") == project]

    now = datetime.now()

    # --- Active work (In Progress work items) ---
    active_work = []
    for entry in entries:
        if entry.get("type") != "work-item":
            continue
        if entry.get("status") != "In Progress":
            continue

        # Read content to count tasks
        content = _read_file_content(entry["path"])
        total_tasks, completed_tasks = (0, 0)
        if content:
            total_tasks, completed_tasks = _count_tasks(content)

        active_work.append({
            "title": entry.get("title", ""),
            "path": entry.get("path", ""),
            "project": entry.get("project"),
            "tags": entry.get("tags", []),
            "last_touched": _humanize_age(best_activity_date(entry)),
            "tasks_total": total_tasks,
            "tasks_completed": completed_tasks,
            "tasks_remaining": total_tasks - completed_tasks,
        })

    # Sort by most recently touched
    active_work.sort(
        key=lambda x: parse_date(
            best_activity_date(
                _get_entry(x["path"]) or {}
            )
        ) or datetime.min,
        reverse=True,
    )

    # --- Recent activity (non-work-item docs updated in last 14 days) ---
    recent_cutoff = (now - timedelta(days=RECENT_DECISION_DAYS)).strftime("%Y-%m-%dT%H:%M")
    recent_items = []
    for entry in entries:
        if entry.get("type") == "work-item":
            continue
        activity = best_activity_date(entry)
        if activity and activity >= recent_cutoff:
            recent_items.append({
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "type": entry.get("type", "document"),
                "date": activity,
                "age": _humanize_age(activity),
            })
    recent_items.sort(key=lambda x: x.get("date", ""), reverse=True)
    recent_items = recent_items[:10]  # Cap at 10

    # --- Stale items (In Progress but untouched for 7+ days) ---
    stale_items = []
    for entry in entries:
        if entry.get("type") != "work-item":
            continue
        if entry.get("status") != "In Progress":
            continue
        activity = best_activity_date(entry)
        age = days_since(activity)
        if age is not None and age >= STALE_IN_PROGRESS_DAYS:
            stale_items.append({
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "days_untouched": age,
                "project": entry.get("project"),
            })
    stale_items.sort(key=lambda x: x["days_untouched"], reverse=True)

    # --- Recent completions (work items in done/ completed in last 14 days) ---
    recent_completions = []
    for entry in entries:
        if entry.get("type") != "work-item":
            continue
        if entry.get("status") != "Complete":
            continue
        activity = best_activity_date(entry)
        if activity and activity >= recent_cutoff:
            recent_completions.append({
                "title": entry.get("title", ""),
                "path": entry.get("path", ""),
                "completed": activity,
            })
    recent_completions.sort(key=lambda x: x.get("completed", ""), reverse=True)

    # --- Planned items (queued for future work) ---
    planned = []
    for entry in entries:
        if entry.get("type") != "work-item":
            continue
        if entry.get("status") != "Planned":
            continue
        planned.append({
            "title": entry.get("title", ""),
            "path": entry.get("path", ""),
            "project": entry.get("project"),
            "tags": entry.get("tags", []),
        })

    return {
        "project_filter": project,
        "active_work": active_work,
        "recent_activity": recent_items,
        "stale_items": stale_items,
        "recent_completions": recent_completions,
        "planned_items": planned[:10],  # Cap
        "summary": {
            "active_count": len(active_work),
            "stale_count": len(stale_items),
            "planned_count": len(planned),
            "recently_completed": len(recent_completions),
        },
    }
