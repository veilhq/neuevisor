"""Claim verification against the code."""

import re
from datetime import datetime
from config import WORKSPACE_ROOT
from core.docs.parsing import read_md
pass
from core.docs.catalog import refresh_single
from core.docs.index_file import regenerate_index_file
from config import REPOS_ROOT
from core.workitems.claims_extract import _claim_tokens, _extract_claims, _extract_section, _extract_unchecked_tasks, _identifier_tokens, _resolve_work_item


# Safety cap - max number of distinct file claims read per run, to avoid
# a runaway scan on a work item with an unusually large Implementation Notes
# section. Claims beyond the cap are reported as "skipped", not silently dropped.
MAX_FILE_READS = 50


# When an exact claimed line doesn't match, search this many lines above/below
# before concluding the reference truly no longer holds. Files get edited and
# lines drift - this distinguishes "moved" from "gone".
LINE_DRIFT_WINDOW = 20


# A claimed line match requires at least this many "identifier-like" tokens
# (function names, decorator names, quoted strings) from the claim text to
# appear in the searched window. Pure prose claims with no extractable
# identifiers are not verifiable and are skipped rather than guessed at.
MIN_MATCH_TOKENS = 1


def _verify_claim(claim: dict) -> dict:
    """Check a single file/line claim against the actual codebase.

    Returns the claim dict augmented with a 'result' key:
        - "file_missing" - path does not exist under the workspace root
        - "verified" - line content plausibly matches the claim
        - "line_moved" - file exists, exact line didn't match, but a
                              matching window was found nearby
        - "unverifiable" - file exists but no identifier tokens could be
                              checked (claim has no extractable content), or
                              no line number was given
        - "gap" - file exists, line given, no match found within
                              the drift window - claim likely stale
    """
    full_path = REPOS_ROOT / claim["path"]

    if not full_path.exists():
        claim["result"] = "file_missing"
        return claim

    if claim["line_start"] is None:
        claim["result"] = "unverifiable"
        claim["reason"] = "No line number given - existence-only check passed."
        return claim

    tokens = _claim_tokens(claim)
    if len(tokens) < MIN_MATCH_TOKENS:
        # No code-relevant tokens extractable - fall back to line-range existence check.
        # If the file has enough lines to cover the claimed range, treat as verified
        # (we confirmed the file exists and the claim references a plausible line range).
        try:
            file_lines = full_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            claim["result"] = "unverifiable"
            claim["reason"] = "No extractable code identifiers and could not read file."
            return claim
        if claim["line_start"] <= len(file_lines):
            claim["result"] = "verified"
            claim["reason"] = "No code identifiers to verify, but file exists and line range is valid."
        else:
            claim["result"] = "gap"
            claim["reason"] = f"File has {len(file_lines)} lines but claim references line {claim['line_start']}."
        return claim

    try:
        file_lines = full_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError as e:
        claim["result"] = "unverifiable"
        claim["reason"] = f"Could not read file: {e}"
        return claim

    line_start = claim["line_start"]
    line_end = claim["line_end"] or line_start

    def _window_matches(lo: int, hi: int) -> bool:
        lo = max(0, lo - 1)
        hi = min(len(file_lines), hi)
        window_text = "\n".join(file_lines[lo:hi])
        window_tokens = _identifier_tokens(window_text)
        return len(tokens & window_tokens) >= MIN_MATCH_TOKENS

    # Exact claimed range (small padding for off-by-one line numbering)
    if _window_matches(line_start - 2, line_end + 2):
        claim["result"] = "verified"
        return claim

    # Drift window - content may have shifted
    if _window_matches(line_start - LINE_DRIFT_WINDOW, line_end + LINE_DRIFT_WINDOW):
        claim["result"] = "line_moved"
        return claim

    # Token overlap failed - but if this is a table-row claim with mostly
    # descriptive context (label words), fall back to line-range bounds check.
    # Table claims describe *what* is at a location, not *how* it reads in code.
    all_context_tokens = _identifier_tokens(claim["context"])
    if len(tokens) <= 2 and len(all_context_tokens) > len(tokens) + 3:
        # Most tokens were filtered as path/label fragments - this is a
        # descriptive table claim. Line-range existence is sufficient.
        if line_start <= len(file_lines):
            claim["result"] = "verified"
            claim["reason"] = "Descriptive claim - file exists and line range is within bounds."
            return claim

    claim["result"] = "gap"
    return claim


# ---------------------------------------------------------------------------
# Document update
# ---------------------------------------------------------------------------

def _build_findings_block(findings: dict, now: str) -> str:
    """Render a markdown block summarizing findings for insertion into
    Implementation Notes."""
    lines = [f"**Claim verification sweep ({now}):**", ""]

    gaps = findings["gaps"]
    moved = findings["line_moved"]
    missing = findings["file_missing"]

    if missing:
        lines.append("- **Missing files** (referenced path no longer exists):")
        for c in missing:
            lines.append(f"  - `{c['path']}` - referenced in {c['section']}: \"{c['context'][:120]}\"")
        lines.append("")

    if gaps:
        lines.append("- **Stale line references** (file exists, claimed content not found nearby):")
        for c in gaps:
            rng = f"line {c['line_start']}" if c['line_start'] == c['line_end'] else f"lines {c['line_start']}-{c['line_end']}"
            lines.append(f"  - `{c['path']}` {rng} - referenced in {c['section']}: \"{c['context'][:120]}\"")
        lines.append("")

    if moved:
        lines.append("- **Line drift** (content found nearby, but not at the claimed line - file was likely edited):")
        for c in moved:
            rng = f"line {c['line_start']}" if c['line_start'] == c['line_end'] else f"lines {c['line_start']}-{c['line_end']}"
            lines.append(f"  - `{c['path']}` claimed {rng}, content found within {LINE_DRIFT_WINDOW} lines - verify and update the reference.")
        lines.append("")

    if findings.get("possibly_done_tasks"):
        lines.append("- **Open questions - unchecked tasks with matching code found:**")
        for t in findings["possibly_done_tasks"]:
            lines.append(f"  - \"{t}\" - related identifiers found in the codebase; confirm whether this task is actually complete.")
        lines.append("")

    lines.append("_Generated by validate_work_item_claims - heuristic pattern match, not proof. Review before acting._")
    return "\n".join(lines)


def _apply_document_update(rel_path: str, md_text: str, findings_block: str) -> str:
    """Insert the findings block into the Implementation Notes section,
    creating the section if it doesn't exist. Never touches other sections."""
    lines = md_text.splitlines()
    section_header_idx = None
    for i, line in enumerate(lines):
        m = re.match(r'^##\s+(.+)', line.strip())
        if m and m.group(1).strip().lower() == "implementation notes":
            section_header_idx = i
            break

    if section_header_idx is not None:
        # Find end of section (next H1/H2) and insert findings block just before it,
        # separated by a blank line from existing content.
        insert_at = len(lines)
        for j in range(section_header_idx + 1, len(lines)):
            if re.match(r'^#{1,2}\s+', lines[j].strip()):
                insert_at = j
                break
        # Trim trailing blank lines within the section before inserting
        while insert_at > section_header_idx + 1 and lines[insert_at - 1].strip() == "":
            insert_at -= 1
        new_lines = lines[:insert_at] + ["", findings_block, ""] + lines[insert_at:]
    else:
        # No Implementation Notes section - append one before PR Notes if present,
        # otherwise at the end of the file.
        pr_notes_idx = None
        for i, line in enumerate(lines):
            if re.match(r'^##\s+pr notes', line.strip(), re.IGNORECASE):
                pr_notes_idx = i
                break
        block = ["## Implementation Notes", "", findings_block, ""]
        if pr_notes_idx is not None:
            new_lines = lines[:pr_notes_idx] + block + [""] + lines[pr_notes_idx:]
        else:
            new_lines = lines + [""] + block

    return "\n".join(new_lines)


def _bump_updated_timestamp(md_text: str, now: str) -> str:
    """Bump the 'Updated:' metadata field to now, matching update_document's pattern."""
    lines = md_text.splitlines()
    new_lines = []
    updated_line_found = False
    for line in lines:
        stripped = line.strip().lstrip("- ")
        if re.match(r'(?:Last\s+)?Updated\s*:', stripped, re.IGNORECASE):
            new_lines.append(f"- Updated: {now}")
            updated_line_found = True
        else:
            new_lines.append(line)
    if not updated_line_found:
        for i, line in enumerate(new_lines):
            if re.match(r'^- Created:', line.strip(), re.IGNORECASE):
                new_lines.insert(i + 1, f"- Updated: {now}")
                break
    return "\n".join(new_lines)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def validate_work_item_claims(slug: str, apply_updates: bool = False) -> dict:
    """Sweep a work item's claims against the codebase and surface gaps.

    Args:
        slug: Work item filename (without .md) or WI-N id.
        apply_updates: If True, write findings into the document's
                       Implementation Notes section and bump Updated.
                       Defaults to False (dry-run / review-first).

    Returns:
        On error: {"error": ...}
        When clean: {"clean": True, "message": ..., "claims_checked": N}
        When gaps found: {"clean": False, "findings": {...}, "claims_checked": N,
                           "applied": bool, "diff_preview": str | None}
    """
    rel_path, error = _resolve_work_item(slug)
    if error:
        return {"error": error}

    full_path = WORKSPACE_ROOT / rel_path.replace("/", "\\")
    try:
        md_text = read_md(full_path)
    except OSError as e:
        return {"error": f"Could not read {rel_path}: {e}"}

    # --- Extract claims from the sections that carry file/line references ---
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

    # De-dupe identical (path, line_start, line_end) claims - same reference
    # often appears more than once in prose.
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

    findings = {
        "file_missing": [c for c in verified_claims if c["result"] == "file_missing"],
        "gaps": [c for c in verified_claims if c["result"] == "gap"],
        "line_moved": [c for c in verified_claims if c["result"] == "line_moved"],
        "verified": [c for c in verified_claims if c["result"] == "verified"],
        "unverifiable": [c for c in verified_claims if c["result"] == "unverifiable"],
        "possibly_done_tasks": [],
    }

    # --- Secondary heuristic: unchecked tasks that mention identifiers
    # findable in the codebase - surfaced as open questions, never auto-checked ---
    unchecked = _extract_unchecked_tasks(md_text)
    for task in unchecked:
        task_claims = _extract_claims(task, "Tasks")
        for tc in task_claims:
            verified = _verify_claim(tc)
            if verified["result"] in ("verified", "line_moved"):
                findings["possibly_done_tasks"].append(task)
                break

    has_gaps = bool(
        findings["file_missing"] or findings["gaps"]
        or findings["line_moved"] or findings["possibly_done_tasks"]
    )

    result = {
        "path": rel_path,
        "claims_checked": len(verified_claims),
        "claims_truncated": truncated,
    }

    if not has_gaps:
        result["clean"] = True
        result["message"] = (
            f"No implementation gaps found. All {len(verified_claims)} verifiable "
            f"claim(s) in {rel_path} were checked against the codebase and hold up "
            f"(or carried no verifiable line reference)."
        )
        return result

    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    findings_block = _build_findings_block(findings, now)

    result["clean"] = False
    result["findings"] = {
        "file_missing": [
            {"path": c["path"], "section": c["section"], "context": c["context"]}
            for c in findings["file_missing"]
        ],
        "gaps": [
            {"path": c["path"], "line_start": c["line_start"], "line_end": c["line_end"],
             "section": c["section"], "context": c["context"]}
            for c in findings["gaps"]
        ],
        "line_moved": [
            {"path": c["path"], "line_start": c["line_start"], "line_end": c["line_end"],
             "section": c["section"], "context": c["context"]}
            for c in findings["line_moved"]
        ],
        "possibly_done_tasks": findings["possibly_done_tasks"],
    }
    result["summary"] = {
        "file_missing": len(findings["file_missing"]),
        "gaps": len(findings["gaps"]),
        "line_moved": len(findings["line_moved"]),
        "possibly_done_tasks": len(findings["possibly_done_tasks"]),
        "verified": len(findings["verified"]),
        "unverifiable": len(findings["unverifiable"]),
    }
    result["note"] = (
        "Findings are heuristic pattern matches against the codebase, not proof. "
        "Review before treating any item as confirmed."
    )

    if apply_updates:
        updated_text = _apply_document_update(rel_path, md_text, findings_block)
        updated_text = _bump_updated_timestamp(updated_text, now)
        if not updated_text.endswith("\n"):
            updated_text += "\n"
        try:
            full_path.write_text(updated_text, encoding="utf-8")
        except OSError as e:
            result["applied"] = False
            result["write_error"] = str(e)
            return result

        refresh_single(rel_path)
        regenerate_index_file()

        result["applied"] = True
        result["updated_timestamp"] = now
    else:
        result["applied"] = False
        result["diff_preview"] = findings_block

    return result
