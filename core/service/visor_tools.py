"""Async wrappers that expose the core hyperspace tools to the visor MCP server."""

import threading
from functools import partial

import anyio

from core import tools

# Tool calls run one at a time on a worker thread, so writes never interleave and the event loop stays free.
_tool_lock = threading.Lock()


def _locked(name: str, kwargs: dict):
    with _tool_lock:
        return tools.TOOLS[name](**kwargs)


async def _run(name: str, **kwargs):
    return await anyio.to_thread.run_sync(partial(_locked, name, kwargs))


async def search_hyperspace(query: str = "", tags: list[str] | None = None, type: str | None = None,
                            limit: int = 20) -> list[dict]:
    return await _run("search_hyperspace", query=query, tags=tags, type=type, limit=limit)


async def recent_activity(days: int = 7) -> list[dict]:
    return await _run("recent_activity", days=days)


async def get_work_items(status: str | None = None, tags: list[str] | None = None,
                         project: str | None = None) -> list[dict]:
    return await _run("get_work_items", status=status, tags=tags, project=project)


async def get_tags() -> dict:
    return await _run("get_tags")


async def add_tag(name: str, category: str, description: str | None = None) -> dict:
    return await _run("add_tag", name=name, category=category, description=description)


async def validate_document(path: str = "") -> dict:
    return await _run("validate_document", path=path)


async def audit_work_item(slug: str) -> dict:
    return await _run("audit_work_item", slug=slug)


async def validate_work_item_claims(slug: str, apply_updates: bool = False) -> dict:
    return await _run("validate_work_item_claims", slug=slug, apply_updates=apply_updates)


async def check_task_progress(slug: str, fetch: bool = True, max_age_days: int = 30) -> dict:
    return await _run("check_task_progress", slug=slug, fetch=fetch,
                      max_age_days=max_age_days if max_age_days and max_age_days > 0 else None)


async def create_document(
    type: str,
    title: str,
    tags: list[str],
    description: str = "",
    project: str | None = None,
    doc_type: str = "Professional",
    directory: str | None = None,
    overview: str | None = None,
    design: str | None = None,
    # Non-nullable empty defaults give clients a plain array/object schema to serialize against.
    acceptance_criteria: dict = {},  # noqa: B006 - read only, never mutated
    tasks: list[str] = [],  # noqa: B006
    open_questions: list[str] = [],  # noqa: B006
    concept: str | None = None,
    key_questions: list[str] = [],  # noqa: B006
    content: str | None = None,
    related: list[str] = [],  # noqa: B006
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
    return await _run("create_document", **locals())


async def update_document(path: str, status: str | None = None, tags: list[str] | None = None,
                          project: str | None = None, doc_type: str | None = None,
                          assignee: str | None = None, horizon: str | None = None) -> dict:
    return await _run("update_document", path=path, status=status, tags=tags, project=project,
                      doc_type=doc_type, assignee=assignee, horizon=horizon)


async def move_work_item(slug: str) -> dict:
    return await _run("move_work_item", slug=slug)


async def end_sprint() -> dict:
    return await _run("end_sprint")


async def stale_documents(days: int = 30) -> dict:
    return await _run("stale_documents", days=days)


async def health_report() -> dict:
    return await _run("health_report")


async def tag_analytics() -> dict:
    return await _run("tag_analytics")


async def session_brief(project: str | None = None) -> dict:
    return await _run("session_brief", project=project)


async def suggest_next_action() -> dict:
    return await _run("suggest_next_action")


async def context_for_work_item(slug: str) -> dict:
    return await _run("context_for_work_item", slug=slug)


async def migrate_document(path: str = "all", dry_run: bool = True) -> dict:
    return await _run("migrate_document", path=path, dry_run=dry_run)


async def get_schema_changelog() -> dict:
    return await _run("get_schema_changelog")


async def suggest_tags(content: str) -> dict:
    return await _run("suggest_tags", content=content)


async def similar_documents(title: str, content: str | None = None) -> dict:
    return await _run("similar_documents", title=title, content=content)


async def outline_work_item(description: str) -> dict:
    return await _run("outline_work_item", description=description)


WRAPPERS = [
    search_hyperspace,
    recent_activity,
    get_work_items,
    get_tags,
    add_tag,
    validate_document,
    audit_work_item,
    validate_work_item_claims,
    check_task_progress,
    create_document,
    update_document,
    move_work_item,
    end_sprint,
    stale_documents,
    health_report,
    tag_analytics,
    session_brief,
    suggest_next_action,
    context_for_work_item,
    migrate_document,
    get_schema_changelog,
    suggest_tags,
    similar_documents,
    outline_work_item,
]
