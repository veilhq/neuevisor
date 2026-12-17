"""Design and infrastructure checks used by the work item audit."""

import re
from core.workitems.claims_extract import _extract_section, _extract_claims, _extract_unchecked_tasks
from core.workitems.claims import _verify_claim, MAX_FILE_READS
from config import REPOS_ROOT


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Steering directory - convention rules live here
STEERING_DIR = REPOS_ROOT / ".kiro" / "steering"


# Keywords that signal new infrastructure proposals in a Design section.
# Each entry is (regex_pattern, category_label, what_to_check).
_NEW_INFRA_SIGNALS = [
    (re.compile(r'\bnew\s+model\b', re.IGNORECASE), "new-model",
     "Check if an existing model or table already captures this data."),
    (re.compile(r'\bnew\s+table\b', re.IGNORECASE), "new-table",
     "Check if an existing table with added columns/indexes could serve."),
    (re.compile(r'\bnew\s+migration\b', re.IGNORECASE), "new-migration",
     "Verify this migration adds genuinely new schema, not something already tracked."),
    (re.compile(r'\bnew\s+signal\b', re.IGNORECASE), "new-signal",
     "Check if an existing signal in the same app already fires on the relevant event."),
    (re.compile(r'\bnew\s+service\b', re.IGNORECASE), "new-service",
     "Check if existing utilities or services already handle this concern."),
    (re.compile(r'\bnew\s+app\b', re.IGNORECASE), "new-app",
     "Verify no existing app covers this domain before creating a new one."),
    (re.compile(r'\bnew\s+endpoint\b', re.IGNORECASE), "new-endpoint",
     "Check if an existing endpoint could be extended with a parameter or action."),
]


# Patterns that indicate a WI is proposing code in a specific location.
# Used to check whether nearby existing patterns are being followed.
_APP_PATH_RE = re.compile(
    r'`(?:cyber-portal|portal-cms)/(?:api|app)/(\w+)/',
)


# Model class definition pattern - for checking what already exists in an app
_MODEL_CLASS_RE = re.compile(r'^class\s+(\w+)\(.*models\.Model\)', re.MULTILINE)


# Signal registration pattern
_SIGNAL_RE = re.compile(r'@receiver\(\w+,\s*sender=(\w+)\)')


# Known audit/history patterns to check against
_HISTORY_PATTERNS = {
    "historic_logs": "Full-snapshot signal-driven audit logs (post_save/pre_delete \u2192 *_Log table)",
    "Organization_Log": "Organization snapshots including NCES fields - already captures all changes",
}


# ---------------------------------------------------------------------------
# Pattern Conformance Checks
# ---------------------------------------------------------------------------

def _check_new_infrastructure(design_text: str, impl_notes: str) -> list[dict]:
    """Scan Design and Implementation Notes for new infrastructure proposals.

    Returns findings when new infra is proposed without evident justification.
    Justification is checked across the ENTIRE Design section - it doesn't need
    to be adjacent to the specific mention. Design sections commonly justify
    new infrastructure in a separate "Pivots" or "Decisions" subsection, not
    inline with the table row that names the new file.
    """
    findings = []
    combined = design_text + "\n" + impl_notes

    # Check the full design section for justification language once
    design_lower = design_text.lower()
    has_global_justification = any(kw in design_lower for kw in [
        "existing", "already", "can't", "cannot", "doesn't support",
        "insufficient", "won't work", "doesn't handle", "no existing",
        "diverge", "not supported", "falls short", "reconsidered",
        "would violate", "overload", "locked", "not modified",
        "untouched", "belongs elsewhere",
    ])

    if has_global_justification:
        # The Design section contains justification language - new infra
        # proposals are likely addressed. Skip flagging.
        return findings

    for pattern, category, guidance in _NEW_INFRA_SIGNALS:
        matches = list(pattern.finditer(combined))
        if not matches:
            continue

        lines = combined.splitlines()
        for m in matches:
            char_pos = m.start()
            line_idx = combined[:char_pos].count('\n')

            findings.append({
                "category": "pattern_conformance",
                "subcategory": category,
                "severity": "advisory",
                "message": (
                    f"Design proposes {category.replace('-', ' ')} without evident "
                    f"justification for why existing infrastructure can't serve. "
                    f"{guidance}"
                    ),
                    "context": lines[line_idx].strip() if line_idx < len(lines) else "",
                    "line_in_section": line_idx + 1,
                })

    return findings


def _check_existing_patterns(design_text: str, md_text: str) -> list[dict]:
    """Check if the WI targets an app that has established patterns the design
    should align with.

    Looks for:
    - App has signals.py -> design should use signals, not inline writes
    - App has a *_Log model in historic_logs -> design should use it, not a new history table
    - App has existing services.py -> business logic should go there, not in views
    """
    findings = []

    # Find which app(s) the WI targets
    app_matches = _APP_PATH_RE.findall(design_text)
    if not app_matches:
        return findings

    target_apps = set(app_matches)

    for app_name in target_apps:
        # Check if this app has a signals.py
        for repo in ("cyber-portal", "portal-cms"):
            signals_path = REPOS_ROOT / repo / "api" / app_name / "signals.py"
            if signals_path.exists():
                # The app uses signals - check if the design mentions inline writes
                # for audit/history/logging
                design_lower = design_text.lower()
                inline_audit_signals = [
                    "write.*history.*in.*view",
                    "write.*log.*in.*partial_update",
                    "write.*log.*in.*create",
                    "write.*audit.*inline",
                    "history.*record.*in.*view",
                ]
                for pat_str in inline_audit_signals:
                    if re.search(pat_str, design_lower):
                        findings.append({
                            "category": "pattern_conformance",
                            "subcategory": "signal-vs-inline",
                            "severity": "advisory",
                            "message": (
                                f"The '{app_name}' app has an established signals.py with "
                                f"post_save/pre_delete handlers for audit logging. "
                                f"The design appears to propose inline writes instead. "
                                f"Verify this aligns with the existing pattern or document "
                                f"why the signal pattern doesn't fit."
                            ),
                            "context": f"{repo}/api/{app_name}/signals.py exists",
                        })
                        break

            # Check for existing *_Log models in historic_logs
            historic_logs_path = REPOS_ROOT / repo / "api" / "historic_logs" / "models.py"
            if historic_logs_path.exists() and app_name in ("logs", "autho"):
                # This repo has historic_logs - check if design proposes a new
                # history/audit model in the main app instead
                new_history_model = re.search(
                    r'class\s+\w*(?:History|Audit|Log)\w*\(.*Model',
                    design_text,
                )
                if new_history_model:
                    findings.append({
                        "category": "pattern_conformance",
                        "subcategory": "history-model-placement",
                        "severity": "advisory",
                        "message": (
                            f"The codebase has a 'historic_logs' app with established "
                            f"*_Log models for audit trails (signal-driven full snapshots). "
                            f"The design proposes a new history/audit model outside that app. "
                            f"Verify the existing Organization_Log (or similar) can't serve "
                            f"this need with an added index or query."
                        ),
                        "context": new_history_model.group(0),
                    })

            # Check for existing services.py
            services_path = REPOS_ROOT / repo / "api" / app_name / "services.py"
            if services_path.exists():
                # Check if design puts business logic in views
                if re.search(r'in.*views?\.py', design_text, re.IGNORECASE):
                    # Only flag if it sounds like business logic, not just a reference
                    if re.search(
                        r'(?:write|create|update|delete|process|handle).*in.*views?\.py',
                        design_text, re.IGNORECASE
                    ):
                        findings.append({
                            "category": "pattern_conformance",
                            "subcategory": "logic-in-views",
                            "severity": "info",
                            "message": (
                                f"The '{app_name}' app has services.py for business logic. "
                                f"The design references writing logic in views.py. "
                                f"Confirm this is appropriate (e.g., thin view delegation) "
                                f"rather than business logic that should live in services."
                            ),
                            "context": f"{repo}/api/{app_name}/services.py exists",
                        })

    return findings


def _check_design_justification(design_text: str) -> list[dict]:
    """Check if the Design section documents decisions about why existing
    patterns were or weren't used.

    A well-formed design section should reference what already exists when
    proposing something new. This check flags designs that propose new
    infrastructure with zero mention of existing alternatives.
    """
    findings = []

    if not design_text.strip():
        return findings

    # Check for new model/table proposals with no mention of existing infrastructure
    proposes_new = any(
        pat.search(design_text) for pat, _, _ in _NEW_INFRA_SIGNALS
    )

    if proposes_new:
        mentions_existing = any(kw in design_text.lower() for kw in [
            "existing", "current", "already", "currently",
            "organization_log", "historic_logs", "signals.py",
            "established pattern", "existing pattern",
        ])
        if not mentions_existing:
            findings.append({
                "category": "steering_compliance",
                "subcategory": "missing-existing-pattern-reference",
                "severity": "advisory",
                "message": (
                    "Design proposes new infrastructure but doesn't reference what "
                    "already exists in the codebase. Per steering ('Existing Patterns "
                    "First'), the Design section should document what was considered "
                    "and why existing infra falls short - or confirm it's being used."
                ),
                "context": "No mention of 'existing', 'current', or known pattern names found in Design.",
            })

    return findings


# ---------------------------------------------------------------------------
# Claims Check (delegated to claims.py)
# ---------------------------------------------------------------------------

def _run_claims_check(md_text: str) -> dict:
    """Run the file/line claim verification against the codebase.

    Returns structured findings matching the claims.py output format.
    """
    design_text = _extract_section(md_text, "design")
    impl_notes = _extract_section(md_text, "implementation notes")
    tasks_text = _extract_section(md_text, "tasks")
    ac_text = _extract_section(md_text, "acceptance criteria")

    all_claims = (
        _extract_claims(design_text, "Design")
        + _extract_claims(impl_notes, "Implementation Notes")
        + _extract_claims(tasks_text, "Tasks")
        + _extract_claims(ac_text, "Acceptance Criteria")
    )

    # De-dupe
    seen = set()
    deduped = []
    for c in all_claims:
        key = (c["path"], c["line_start"], c["line_end"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(c)

    truncated = False
    if len(deduped) > MAX_FILE_READS:
        deduped = deduped[:MAX_FILE_READS]
        truncated = True

    verified_claims = [_verify_claim(c) for c in deduped]

    # Possibly-done tasks heuristic
    unchecked = _extract_unchecked_tasks(md_text)
    possibly_done = []
    for task in unchecked:
        task_claims = _extract_claims(task, "Tasks")
        for tc in task_claims:
            verified = _verify_claim(tc)
            if verified["result"] in ("verified", "line_moved"):
                possibly_done.append(task)
                break

    return {
        "file_missing": [c for c in verified_claims if c["result"] == "file_missing"],
        "gaps": [c for c in verified_claims if c["result"] == "gap"],
        "line_moved": [c for c in verified_claims if c["result"] == "line_moved"],
        "verified": [c for c in verified_claims if c["result"] == "verified"],
        "unverifiable": [c for c in verified_claims if c["result"] == "unverifiable"],
        "possibly_done_tasks": possibly_done,
        "claims_checked": len(verified_claims),
        "truncated": truncated,
    }
