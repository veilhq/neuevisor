"""check_task_progress tool."""

from config import WORKSPACE_ROOT
from core.docs.people import _initials
from core.docs.parsing import read_md, _extract_assignee_from_text
from config import REPOS_ROOT
from core.workitems.claims_extract import _resolve_work_item
from core.workitems import git_evidence as ge
from core.workitems.task_evidence import _match_in_diffs, _match_in_tree, candidate_branches, gather_evidence, narrow_repos_by_content, referenced_repos
from core.workitems.task_parse import extract_tasks


def classify(task: dict, diff_hits: list[dict], tree_facts: list[dict]) -> dict:
    """Assign a verdict and confidence to one task.

    Verdicts:
      satisfied     strong evidence the work landed
      likely        the right files were modified, but completion isn't proven
      not_found     nothing touched the referenced files
      unassessable  no resolvable file reference in the task text
    """
    if not task["assessable"]:
        return {"verdict": "unassessable", "confidence": "none",
                "why": "no resolvable file reference in task text"}

    # Renames are decided by which side of the change is in the file. Skipped
    # when a diff already shows the file added or renamed - a branch record is
    # stronger evidence than inspecting the base tree's content, and running
    # this first would discard it.
    if task.get("rename") and not any(
            h["change_type"] in ("A", "R", "C") for h in diff_hits):
        old, new = task["rename"]
        for f in tree_facts:
            if f["rename_new_present"] and not f["rename_old_present"]:
                return {"verdict": "satisfied", "confidence": "strong",
                        "why": f"{f['path']} uses {new} and no longer contains {old}"}
            if f["rename_new_present"] and f["rename_old_present"]:
                return {"verdict": "likely", "confidence": "moderate",
                        "why": f"{f['path']} contains both {old} and {new}"
                               " - rename appears partial"}
            if f["rename_old_present"]:
                return {"verdict": "not_found", "confidence": "strong",
                        "why": f"{f['path']} still contains {old} - rename not done"}
        # Neither side found: the file reference is probably pointing elsewhere.
        if tree_facts:
            return {"verdict": "not_found", "confidence": "weak",
                    "why": f"neither {old} nor {new} found in the referenced file"}

    # Removal tasks are proven by absence, not presence.
    if task["removal"]:
        for f in tree_facts:
            # Absence alone is not removal evidence - the path may never have
            # existed there. A task cites `.ebextensions/02_db-migrate.config`
            # while the file lives at `api/.ebextensions/...`, so it reads as
            # absent on every ref. Require it to still exist on a later ref,
            # which is what distinguishes "removed on dev" from "wrong path".
            if not f["on_base"] and f["tier_present"]:
                return {"verdict": "satisfied", "confidence": "strong",
                        "why": f"{f['path']} is gone from {f['repo']}'s base branch but "
                               f"still on {f['tier_present']} - removal landed"}
        for h in diff_hits:
            if h["change_type"] == "D":
                return {"verdict": "satisfied", "confidence": "strong",
                        "why": f"{h['branch']} deletes {h['path']}"}
        # Symbol-level removal: the file survives but a cited identifier is gone
        # from it. Evaluated per symbol, not across all of them - a task citing
        # several identifiers (or carrying an annotation that adds incidental
        # ones) would otherwise fail the check because some unrelated token is
        # still present. Requires the symbol to have existed on an older ref,
        # so a file that never contained it does not read as a completed removal.
        for f in tree_facts:
            removed = [s for s in f["symbols_on_older"] if s not in f["symbols_present"]]
            if f["on_base"] and removed:
                return {"verdict": "satisfied", "confidence": "strong",
                        "why": f"{f['path']} contained {', '.join(removed[:3])} on "
                               f"{f['older_ref']} and no longer does on the base "
                               "branch - removal landed"}
        # Absent everywhere means the reference does not resolve, not that the
        # work is done.
        if any(not f["on_base"] and not f["tier_present"] for f in tree_facts):
            return {"verdict": "not_found", "confidence": "weak",
                    "why": "referenced path does not exist on any ref - "
                           "the task's path is probably stale or relative"}
        if tree_facts or diff_hits:
            return {"verdict": "not_found", "confidence": "moderate",
                    "why": "referenced files still present on the base branch"}
        return {"verdict": "not_found", "confidence": "weak",
                "why": "no branch or tree evidence for the referenced files"}

    # Addition / modification tasks.
    adds = [h for h in diff_hits if h["change_type"] in ("A", "R", "C")]
    if adds:
        h = adds[0]
        detail = (f"{h['branch']} renames {h['old_path']} -> {h['path']}"
                  if h["change_type"] in ("R", "C")
                  else f"{h['branch']} adds {h['path']}")
        # A task that rewrites or replaces something presumes it already exists,
        # so an add record probably belongs to whatever created the file - often
        # an earlier story on a sibling branch by the same author.
        if task.get("modification") and h["change_type"] == "A":
            return {"verdict": "likely", "confidence": "weak",
                    "why": f"{detail}, but this task describes modifying existing code"
                           " - the add likely belongs to earlier work"}
        return {"verdict": "satisfied", "confidence": "strong", "why": detail}

    # Merged work: present on the integration branch but not yet on main means
    # it was added since the last release, which attributes it to recent work.
    for f in tree_facts:
        if f["on_base"] and f["tier_present"] and f["tier_present"] != "main":
            return {"verdict": "satisfied", "confidence": "strong",
                    "why": f"{f['path']} exists on {f['tier_present']} but not main"
                           " - landed since the last release"}

    # Relocation: stated path is empty but the basename lives elsewhere. Only
    # "likely" - a relocation is ambiguous on its own. It may mean the file
    # moved (task done, different path) or that the stated path is simply wrong
    # and the file sits where it always did (task not done). A CMS task
    # cites `seed_data/permissions.json` while the file is at
    # `api/seed_data/permissions.json`, which is a prefix mismatch rather than a
    # completed move. Genuine relocations that were done also produce a diff
    # add record, which the stronger branch above already catches.
    for f in tree_facts:
        if f["relocated_to"]:
            return {"verdict": "likely", "confidence": "moderate",
                    "why": f"stated path {f['path']} is absent; a file of that name "
                           f"exists at {', '.join(f['relocated_to'][:2])} - verify "
                           "whether this is a completed move or a stale path"}

    mods = [h for h in diff_hits if h["change_type"] == "M"]
    if mods:
        return {"verdict": "likely", "confidence": "moderate",
                "why": f"{mods[0]['branch']} modifies {mods[0]['path']}"
                       " - work happened here, completion not proven"}

    # Symbol confirmation in an existing file: weaker than a diff record, but it
    # shows the named identifier is actually there rather than only the file.
    for f in tree_facts:
        if f["on_base"] and task["symbols"] and f["symbols_present"]:
            return {"verdict": "likely", "confidence": "moderate",
                    "why": f"{f['path']} contains {', '.join(f['symbols_present'][:3])}"
                           " - cannot date the change from tree state alone"}

    for f in tree_facts:
        if f["on_base"] and f["tier_present"] == "main":
            return {"verdict": "likely", "confidence": "weak",
                    "why": f"{f['path']} exists everywhere including main"
                           " - cannot attribute to this task"}

    return {"verdict": "not_found", "confidence": "moderate",
            "why": "no candidate branch touched the referenced files"}


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def check_task_progress(slug: str, fetch: bool = True,
                        max_age_days: int | None = 30) -> dict:
    """Report which of a work item's tasks are supported by git evidence.

    Args:
        slug: Work item slug or ID (e.g. 'WI-N').
        fetch: Fetch the referenced repos first. Only pushed work is visible to
               git, so skipping this reads whatever refs are already local.
        max_age_days: Age window for candidate branches. None for no limit.

    Returns a dict with per-task findings plus coverage counts. Never writes.
    """
    rel_path, err = _resolve_work_item(slug)
    if err:
        return {"ok": False, "error": err}

    doc = WORKSPACE_ROOT / rel_path
    md = read_md(doc)

    assignee = _extract_assignee_from_text(md)
    tasks = extract_tasks(md)
    if not tasks:
        return {"ok": False, "error": f"{rel_path} has no Tasks section"}

    repos = ge.discover_repos(REPOS_ROOT)
    all_paths = sorted({p for t in tasks for p in t["paths"]})
    all_bn = sorted({b for t in tasks for b in t["basenames"]})

    # Prefer repo-prefixed paths; fall back to asking which repos actually
    # contain the referenced files. Scanning every repo would pull in unrelated
    # branches as candidates and add noise to every finding.
    scoped = referenced_repos(md, set(repos))
    scope_basis = "path prefix"
    if not scoped:
        scoped = narrow_repos_by_content(repos, all_paths, all_bn)
        scope_basis = "file content"
    if not scoped:
        scoped = list(repos)
        scope_basis = "fallback: all repos"

    fetch_results = {}
    if fetch:
        fetch_results = ge.fetch_repos([repos[r] for r in scoped if r in repos])

    per_repo, disagreements = {}, []
    for name in scoped:
        if name not in repos:
            continue
        cand = candidate_branches(repos[name], assignee or "", max_age_days)
        disagreements.extend(cand["disagreements"])
        repo_paths = [p for p in all_paths if p.split("/", 1)[0] == name] or all_paths
        per_repo[name] = {
            "candidates": cand,
            "evidence": gather_evidence(name, repos[name], cand["branches"],
                                        repo_paths, all_bn),
            "fetch_age_hours": ge.fetch_age_hours(repos[name]),
        }

    findings = []
    for t in tasks:
        diff_hits, tree_facts = [], []
        for name, blob in per_repo.items():
            diff_hits.extend(_match_in_diffs(t, name, blob["evidence"]))
            tree_facts.extend(_match_in_tree(t, name, blob["evidence"]))
        verdict = classify(t, diff_hits, tree_facts)
        findings.append({
            "line": t["line"], "checked": t["checked"],
            "text": t["text"][:160],
            "removal": t["removal"],
            **verdict,
            "evidence": diff_hits[:4],
        })

    assessable = [f for f in findings if f["verdict"] != "unassessable"]
    satisfied = [f for f in assessable if f["verdict"] == "satisfied"]
    # Only unchecked-but-satisfied tasks are actionable.
    actionable = [f for f in satisfied if not f["checked"]]

    return {
        "ok": True,
        "work_item": rel_path,
        "assignee": assignee,
        "assignee_initials": _initials(assignee) if assignee else None,
        "repos_scoped": scoped,
        "scope_basis": scope_basis,
        "fetched": fetch_results,
        "freshness_hours": {n: b["fetch_age_hours"] for n, b in per_repo.items()},
        "branch_candidates": {
            n: [b["short"] for b in b_["candidates"]["branches"]]
            for n, b_ in per_repo.items()
        },
        "author_prefix_disagreements": disagreements,
        "coverage": {
            "tasks_total": len(tasks),
            "assessed": len(assessable),
            "unassessable": len(tasks) - len(assessable),
            "satisfied": len(satisfied),
            "likely": sum(1 for f in assessable if f["verdict"] == "likely"),
            "not_found": sum(1 for f in assessable if f["verdict"] == "not_found"),
            "already_checked": sum(1 for f in findings if f["checked"]),
            "actionable": len(actionable),
        },
        "actionable_lines": [f["line"] for f in actionable],
        "findings": findings,
        "note": (
            "Only pushed work is visible to git - a teammate working locally "
            "produces no evidence. Findings are advisory; this tool never edits "
            "a document."
        ),
    }
