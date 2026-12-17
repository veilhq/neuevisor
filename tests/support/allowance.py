"""Known differences between the previous core and the template-driven core.

Each is a case where a template file requires something the old Python tables did not,
or the old tables required something the templates dropped. The template wins.
"""
import re

# Sections whose required-ness changed in the templates.
DRIFT_SECTIONS = {"acceptance criteria", "testing", "key questions", "consequences", "references", "related"}
# Old creation omitted Tasks on bug and spike documents; the new core fills it.
CREATE_ONLY_SECTIONS = DRIFT_SECTIONS | {"tasks"}

_MISSING = re.compile(r"^Missing required section '## (.+?)' for ")


def _drops(item, sections) -> bool:
    if not isinstance(item, dict) or item.get("rule") != "structure-missing-section":
        return False
    m = _MISSING.match(item.get("message", ""))
    return bool(m) and m.group(1).lower() in sections


def filter_violations(items: list, sections=DRIFT_SECTIONS) -> list:
    return [v for v in items if not _drops(v, sections)]


def comparable(label: str, result):
    """Reduce a step result to the parts that must match exactly."""
    if label in ("validate_all", "health"):
        data = result["current"] if label == "health" else result
        by_file = result["violations_by_file"]
        kept = {f: filter_violations(v, CREATE_ONLY_SECTIONS if "parity" in f else DRIFT_SECTIONS)
                for f, v in by_file.items()}
        return {"files": {f: v for f, v in kept.items() if v},
                "total": data.get("total", data.get("total_documents")),
                "skipped": data.get("skipped"),
                "template_drift": result.get("template_drift")}
    if label == "validate_bad_idea":
        return {**result, "violations": filter_violations(result["violations"])}
    if label.startswith("create_") and isinstance(result, dict) and "warnings" in result:
        return {**result, "warnings": filter_violations(result["warnings"], CREATE_ONLY_SECTIONS)}
    if label == "tree_final":
        return {k: v["sha1"] for k, v in result.items() if "text" not in v}
    return result
