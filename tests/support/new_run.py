"""Run the scenario against the new core (call after bootstrap is imported)."""
import json

from tests.support import bootstrap, scenario


def run_all() -> list[dict]:
    from core.docs.catalog import rebuild_index
    from core.index import access
    from core.index.engine import get_rag
    from core.tools import TOOLS
    rebuild_index()
    get_rag().reindex_changed()
    access.use_engine(get_rag())
    out = []
    for label, tool, kwargs in scenario.STEPS:
        if tool == "__tree__":
            res = scenario.tree_digest(bootstrap.WORKSPACE)
        else:
            try:
                res = TOOLS[tool](**kwargs)
            except Exception as exc:
                res = {"exception": type(exc).__name__, "detail": str(exc)}
        out.append({"label": label, "tool": tool,
                    "result": scenario.normalize(res, str(bootstrap.WORKSPACE))})
    return out


def load_golden() -> list[dict]:
    path = bootstrap.APP / "tests" / "golden" / "old_core.json"
    return json.loads(path.read_text(encoding="ascii"))
