"""Tool table: tool name to the callable that implements it."""

from core.crud.create import create_document
from core.crud.migration import get_schema_changelog, migrate_document
from core.crud.update import move_work_item, update_document
from core.index import access
from core.insight.analytics import health_report, stale_documents, tag_analytics
from core.insight.brief import session_brief
from core.insight.intelligence import context_for_work_item, suggest_next_action
from core.insight.outline import outline_work_item
from core.insight.similar import similar_documents
from core.insight.tag_suggest import suggest_tags
from core.search.search import get_work_items, recent_activity, search_hyperspace
from core.search.tags import add_tag, get_tags
from core.validate.validation import validate_all, validate_single
from core.workitems.audit import audit_work_item
from core.workitems.claims import validate_work_item_claims
from core.workitems.sprint import end_sprint
from core.workitems.task_progress import check_task_progress


def validate_document(path: str = "") -> dict:
    """Validate one document, or every document when path is empty or 'all'."""
    return validate_all() if path in ("", "all") else validate_single(path)


def semantic_search(**kwargs):
    """Hybrid semantic search over the index, served by the index service."""
    return access.search(**kwargs)


TOOLS = {
    "search_hyperspace": search_hyperspace, "recent_activity": recent_activity,
    "get_work_items": get_work_items, "get_tags": get_tags, "add_tag": add_tag,
    "validate_document": validate_document, "audit_work_item": audit_work_item,
    "validate_work_item_claims": validate_work_item_claims,
    "check_task_progress": check_task_progress, "create_document": create_document,
    "update_document": update_document, "move_work_item": move_work_item,
    "end_sprint": end_sprint, "stale_documents": stale_documents,
    "health_report": health_report, "tag_analytics": tag_analytics,
    "session_brief": session_brief, "suggest_next_action": suggest_next_action,
    "context_for_work_item": context_for_work_item, "migrate_document": migrate_document,
    "get_schema_changelog": get_schema_changelog, "suggest_tags": suggest_tags,
    "similar_documents": similar_documents, "outline_work_item": outline_work_item,
    "semantic_search": semantic_search,
}
