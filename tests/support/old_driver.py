"""Runs inside a temp copy of the old core and dumps scenario results as JSON."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
import _freeze  # noqa: E402
_freeze.install()
sys.path.insert(0, str(ROOT / ".hypervisor"))
sys.path.insert(0, str(ROOT / ".hyperkit" / "python"))
(ROOT / ".hypervisor" / ".app_running").write_text(str(os.getpid()), encoding="ascii")

import _scenario  # noqa: E402
from hv_mcp.index import rebuild_index  # noqa: E402
from hv_mcp.rag import get_rag  # noqa: E402
from hv_mcp.search import search_hyperspace, recent_activity, get_work_items  # noqa: E402
from hv_mcp.tags import get_tags, add_tag  # noqa: E402
from hv_mcp.validation import validate_single, validate_all  # noqa: E402
from hv_mcp.audit import audit_work_item  # noqa: E402
from hv_mcp.claims import validate_work_item_claims  # noqa: E402
from hv_mcp.task_progress import check_task_progress  # noqa: E402
from hv_mcp.crud import create_document, update_document, move_work_item  # noqa: E402
from hv_mcp.sprint import end_sprint  # noqa: E402
from hv_mcp.analytics import stale_documents, health_report, tag_analytics  # noqa: E402
from hv_mcp.intelligence import session_brief, suggest_next_action, context_for_work_item  # noqa: E402
from hv_mcp.migration import migrate_document, get_schema_changelog  # noqa: E402
from hv_mcp.generation import suggest_tags, similar_documents, outline_work_item  # noqa: E402


def _validate(path=""):
    return validate_all() if path in ("", "all") else validate_single(path)


TOOLS = {
    "search_hyperspace": search_hyperspace, "recent_activity": recent_activity,
    "get_work_items": get_work_items, "get_tags": get_tags, "add_tag": add_tag,
    "validate_document": _validate, "audit_work_item": audit_work_item,
    "validate_work_item_claims": validate_work_item_claims,
    "check_task_progress": check_task_progress, "create_document": create_document,
    "update_document": update_document, "move_work_item": move_work_item,
    "end_sprint": end_sprint, "stale_documents": stale_documents,
    "health_report": health_report, "tag_analytics": tag_analytics,
    "session_brief": session_brief, "suggest_next_action": suggest_next_action,
    "context_for_work_item": context_for_work_item, "migrate_document": migrate_document,
    "get_schema_changelog": get_schema_changelog, "suggest_tags": suggest_tags,
    "similar_documents": similar_documents, "outline_work_item": outline_work_item,
    "semantic_search": lambda **kw: get_rag().search(**kw),
}


def main(out: str) -> None:
    workspace = ROOT
    rebuild_index()
    get_rag().reindex_changed()
    results = []
    for label, tool, kwargs in _scenario.STEPS:
        if tool == "__tree__":
            res = _scenario.tree_digest(workspace)
        else:
            try:
                res = TOOLS[tool](**kwargs)
            except Exception as exc:  # recorded as data
                res = {"exception": type(exc).__name__}
        results.append({"label": label, "tool": tool, "result": _scenario.normalize(res, str(ROOT))})
    Path(out).write_text(json.dumps(results, indent=1, ensure_ascii=True, sort_keys=True), encoding="ascii")


if __name__ == "__main__":
    main(sys.argv[1])
