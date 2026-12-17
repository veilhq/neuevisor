"""audit_work_item tool."""

from config import WORKSPACE_ROOT
from core.docs.parsing import read_md
from core.workitems.claims_extract import _resolve_work_item, _extract_section
from core.workitems.audit_checks import _check_design_justification, _check_existing_patterns, _check_new_infrastructure, _run_claims_check
from core.workitems.audit_questions import _resolve_open_questions


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------

def audit_work_item(slug: str) -> dict:
    """Comprehensive reality check for a work item.

    Runs four layers of checks:
    1. Claim verification - file/line references against the actual codebase
    2. Pattern conformance - does the design align with established codebase patterns?
    3. Steering compliance - are conventions being followed (justification, existing patterns)?
    4. Open questions resolution - searches the codebase for evidence that may answer
       unresolved questions in the ## Open Questions section

    All findings are advisory. This tool never modifies documents.

    Args:
        slug: Work item filename (without .md) or WI-N id.

    Returns:
        Structured audit results with findings grouped by category.
    """
    rel_path, error = _resolve_work_item(slug)
    if error:
        return {"error": error}

    full_path = WORKSPACE_ROOT / rel_path.replace("/", "\\")
    try:
        md_text = read_md(full_path)
    except OSError as e:
        return {"error": f"Could not read {rel_path}: {e}"}

    # --- Extract key sections ---
    design_text = _extract_section(md_text, "design")
    impl_notes = _extract_section(md_text, "implementation notes")

    # --- Layer 1: Claim verification ---
    claims_result = _run_claims_check(md_text)

    # --- Layer 2: Pattern conformance ---
    pattern_findings = []
    pattern_findings.extend(_check_new_infrastructure(design_text, impl_notes))
    pattern_findings.extend(_check_existing_patterns(design_text, md_text))

    # --- Layer 3: Steering compliance ---
    steering_findings = []
    steering_findings.extend(_check_design_justification(design_text))

    # --- Layer 4: Open questions resolution ---
    open_questions_results = _resolve_open_questions(md_text)

    # --- Build result ---
    claims_has_issues = bool(
        claims_result["file_missing"]
        or claims_result["gaps"]
        or claims_result["line_moved"]
        or claims_result["possibly_done_tasks"]
    )

    result = {
        "path": rel_path,
        "clean": not claims_has_issues and not pattern_findings and not steering_findings,
    }

    # Claims section
    result["claims"] = {
        "checked": claims_result["claims_checked"],
        "truncated": claims_result["truncated"],
        "verified": len(claims_result["verified"]),
        "unverifiable": len(claims_result["unverifiable"]),
        "issues": {},
    }
    if claims_result["file_missing"]:
        result["claims"]["issues"]["file_missing"] = [
            {"path": c["path"], "section": c["section"], "context": c["context"]}
            for c in claims_result["file_missing"]
        ]
    if claims_result["gaps"]:
        result["claims"]["issues"]["stale_references"] = [
            {"path": c["path"], "line_start": c["line_start"],
             "line_end": c["line_end"], "section": c["section"], "context": c["context"]}
            for c in claims_result["gaps"]
        ]
    if claims_result["line_moved"]:
        result["claims"]["issues"]["line_drift"] = [
            {"path": c["path"], "line_start": c["line_start"],
             "line_end": c["line_end"], "section": c["section"], "context": c["context"]}
            for c in claims_result["line_moved"]
        ]
    if claims_result["possibly_done_tasks"]:
        result["claims"]["issues"]["possibly_done_tasks"] = claims_result["possibly_done_tasks"]

    # Pattern conformance section
    result["pattern_conformance"] = {
        "findings": pattern_findings,
        "count": len(pattern_findings),
    }

    # Steering compliance section
    result["steering_compliance"] = {
        "findings": steering_findings,
        "count": len(steering_findings),
    }

    # Open questions resolution section
    if open_questions_results:
        result["open_questions"] = {
            "count": len(open_questions_results),
            "with_evidence": sum(
                1 for q in open_questions_results if q["resolution_hint"] == "evidence_found"
            ),
            "questions": open_questions_results,
        }

    # Summary
    total_issues = (
        len(claims_result["file_missing"])
        + len(claims_result["gaps"])
        + len(claims_result["line_moved"])
        + len(claims_result["possibly_done_tasks"])
        + len(pattern_findings)
        + len(steering_findings)
    )

    result["summary"] = {
        "total_findings": total_issues,
        "claims_issues": (
            len(claims_result["file_missing"])
            + len(claims_result["gaps"])
            + len(claims_result["line_moved"])
            + len(claims_result["possibly_done_tasks"])
        ),
        "pattern_conformance_issues": len(pattern_findings),
        "steering_compliance_issues": len(steering_findings),
        "claims_verified": len(claims_result["verified"]),
        "open_questions_researched": len(open_questions_results),
        "open_questions_with_evidence": sum(
            1 for q in open_questions_results if q["resolution_hint"] == "evidence_found"
        ),
    }

    if result["clean"]:
        result["message"] = (
            f"Work item passes all checks. {claims_result['claims_checked']} claim(s) "
            f"verified against the codebase, no pattern conformance issues, "
            f"steering compliance satisfied."
        )
    else:
        result["note"] = (
            "All findings are advisory - heuristic pattern matching, not proof. "
            "Review each finding and confirm or dismiss."
        )

    return result
