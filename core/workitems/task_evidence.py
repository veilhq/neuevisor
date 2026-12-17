"""Repository and branch evidence for task references."""

from pathlib import Path
from core.docs.people import _initials
from core.workitems import git_evidence as ge
from core.workitems.task_parse import _PATH_RE


def referenced_repos(md_text: str, known_repos: set[str]) -> list[str]:
    """Which repos a work item touches, from every path it mentions.

    Scans the whole document (tasks plus the Implementation Notes location
    table) because the table is the most reliable signal for repo scoping even
    though it cannot be attributed to individual tasks.

    Returns [] when no path carries a repo prefix - many work items write
    repo-relative paths like `api/permissions/foo.py`. Callers should fall back
    to narrow_repos_by_content() rather than scanning every repo, which pulls in
    unrelated branches as candidates.
    """
    found = []
    for path in _PATH_RE.findall(md_text):
        head = path.split("/", 1)[0]
        if head in known_repos and head not in found:
            found.append(head)
    return found


def narrow_repos_by_content(repos: dict[str, Path], paths: list[str],
                            basenames: list[str]) -> list[str]:
    """Repos whose base tree actually contains any referenced file.

    Fallback for work items that write repo-relative paths with no prefix. One
    `ls-tree` per repo, then set membership - cheaper than diffing candidate
    branches in repos the work item never touches.
    """
    want_paths = {p.lower() for p in paths}
    want_bn = {b.lower() for b in basenames}
    hits = []
    for name, path in repos.items():
        base = ge.base_branch(path)
        listing = ge._git(path, "ls-tree", "-r", "--name-only",
                          f"origin/{base}", check=False)
        if not listing:
            continue
        tracked = listing.splitlines()
        lowered = {t.lower() for t in tracked}
        if want_paths & lowered:
            hits.append(name)
            continue
        if want_bn and {t.rsplit("/", 1)[-1].lower() for t in tracked} & want_bn:
            hits.append(name)
    return hits


# ---------------------------------------------------------------------------
# Assignee resolution
# ---------------------------------------------------------------------------

def candidate_branches(repo_path: Path, assignee: str, max_age_days: int | None) -> dict:
    """Branches in one repo plausibly belonging to `assignee`.

    Two independent signals, both cheap since list_branches already returns
    author and prefix:

      commit author - always present, so this is primary
      branch prefix - absent on branches like `qa`, `portal-terraform`,
                      `test/wave3-only`, `hotfix/copyright`, so corroborating only

    Disagreement between them (someone pushing to a colleague's branch) is
    reported rather than suppressed.
    """
    want = _initials(assignee) if assignee else None
    branches = ge.list_branches(repo_path, max_age_days=max_age_days)

    mine, disagreements = [], []
    for b in branches:
        by_author = bool(want) and _initials(b["author"] or "") == want
        by_prefix = bool(want) and (b["prefix"] or "").upper() == want
        if by_author or by_prefix:
            b = {**b, "matched_by": "both" if (by_author and by_prefix)
                 else ("author" if by_author else "prefix")}
            mine.append(b)
            if by_author != by_prefix and b["prefix"]:
                disagreements.append({
                    "branch": b["short"], "author": b["author"],
                    "prefix": b["prefix"], "matched_by": b["matched_by"],
                })
    return {"branches": mine, "disagreements": disagreements, "scanned": len(branches)}


# ---------------------------------------------------------------------------
# Evidence gathering
# ---------------------------------------------------------------------------

def _prefer_narrower(branches: list[dict], diffs: dict[str, list[dict]]) -> set[str]:
    """Names of branches whose changed-file set is a strict superset of another's.

    Sequential stacks diff against the base, so a later stage contains every
    earlier stage's files. Crediting a work item for the whole stack over-claims,
    so the wider branch is demoted to context.
    """
    sets = {name: {d["path"] for d in ds} for name, ds in diffs.items() if ds}
    wider = set()
    for a, sa in sets.items():
        for b, sb in sets.items():
            if a != b and sb < sa:      # sa strictly contains sb
                wider.add(a)
                break
    return wider


def gather_evidence(repo_name: str, repo_path: Path, branches: list[dict],
                    paths: list[str], basenames: list[str]) -> dict:
    """Collect diff and tree evidence for one repo.

    Diffs only unmerged branches - a merged branch yields an empty three-dot
    diff, so merged work is read from tree state instead.
    """
    base = ge.base_branch(repo_path)

    diffs: dict[str, list[dict]] = {}
    for b in branches:
        if b["merged"]:
            continue
        try:
            diffs[b["short"]] = ge.diff_evidence(repo_path, b["name"], base)
        except ge.GitEvidenceError:
            diffs[b["short"]] = []

    wider = _prefer_narrower(branches, diffs)

    # Strip the repo prefix - git paths are repo-relative.
    rel_paths = []
    for p in paths:
        head, _, rest = p.partition("/")
        rel_paths.append(rest if head == repo_name and rest else p)

    tree = ge.tree_evidence(repo_path, rel_paths) if rel_paths else {}

    # Resolve basename-only references to real paths, so tasks that name a file
    # without a path still get tree evidence. One ls-tree for the whole repo
    # beats one find_by_basename call per basename.
    basename_paths: dict[str, list[str]] = {}
    if basenames:
        want = {b.lower() for b in basenames}
        listing = ge._git(repo_path, "ls-tree", "-r", "--name-only",
                          f"origin/{base}", check=False)
        for tracked in listing.splitlines():
            bn = tracked.rsplit("/", 1)[-1].lower()
            if bn in want:
                basename_paths.setdefault(bn, []).append(tracked)

    resolved = sorted({p for ps in basename_paths.values() for p in ps})
    basename_tree = ge.tree_evidence(repo_path, resolved) if resolved else {}

    # Locate files whose stated path is absent from the base tree; they may have
    # landed elsewhere. This is what catches the migration_utils.py case.
    relocated: dict[str, list[str]] = {}
    for p, st in tree.items():
        if not st.get(base):
            bn = p.rsplit("/", 1)[-1]
            hits = [h for h in ge.find_by_basename(repo_path, base, bn) if h != p]
            if hits:
                relocated[p] = hits

    return {
        "base": base,
        "repo_path": repo_path,
        "diffs": diffs,
        "wider_branches": sorted(wider),
        "tree": tree,
        "basename_paths": basename_paths,
        "basename_tree": basename_tree,
        "relocated": relocated,
        "merged_branches": [b["short"] for b in branches if b["merged"]],
        "unmerged_branches": [b["short"] for b in branches if not b["merged"]],
    }


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def _match_in_diffs(task: dict, repo_name: str, ev: dict) -> list[dict]:
    """Diff records in this repo matching the task's paths or basenames.

    Honours the task's repo hint: a "**CMS**:" task must not be satisfied by
    cyber-portal evidence just because both repos contain a file of the same name.
    """
    if task.get("repo_hint") and task["repo_hint"] != repo_name:
        return []

    wanted_bn = {b.lower() for b in task["basenames"]}
    wanted_paths = set()
    for p in task["paths"]:
        head, _, rest = p.partition("/")
        wanted_paths.add((rest if head == repo_name and rest else p).lower())

    hits = []
    for branch, records in ev["diffs"].items():
        if branch in ev["wider_branches"]:
            continue
        for rec in records:
            path_l = rec["path"].lower()
            old_l = (rec["old_path"] or "").lower()
            if (path_l in wanted_paths or old_l in wanted_paths
                    or path_l.rsplit("/", 1)[-1] in wanted_bn
                    or (old_l and old_l.rsplit("/", 1)[-1] in wanted_bn)):
                hits.append({"repo": repo_name, "branch": branch, **rec})
    return hits


def _match_in_tree(task: dict, repo_name: str, ev: dict) -> list[dict]:
    """Tree-state facts relevant to this task, including relocations.

    Covers both explicit paths and basename-only references. The latter matters:
    A work item's tasks name `AnalyticsContext.js` and `RangeAnalyticsTab.js` with no
    path, and its branches are merged, so without basename resolution the item
    yields no evidence at all despite four tasks being demonstrably done.
    """
    base = ev["base"]
    out = []
    seen = set()

    if task.get("repo_hint") and task["repo_hint"] != repo_name:
        return []

    def _fact(rel: str, via: str):
        st = ev["tree"].get(rel) or ev["basename_tree"].get(rel)
        if not st or rel in seen:
            return
        seen.add(rel)

        # Which cited symbols appear in the file on the base branch, and which
        # appeared on an older release ref. Both are needed: absence on base is
        # only removal evidence if the symbol was there before. Without the
        # older-ref check, "RUN_SEED absent from application-init's
        # variables.tf" reads as a completed removal when the variable was
        # never in that repo at all.
        on_base, on_older, older_ref = [], [], None
        if task["symbols"]:
            if st.get(base):
                on_base = ge.file_contains(ev["repo_path"], base, rel, task["symbols"])
            for ref in ("main", "qa"):
                if ref != base and st.get(ref):
                    older_ref = ref
                    on_older = ge.file_contains(ev["repo_path"], ref, rel, task["symbols"])
                    break

        # Rename direction. Both sides are checked in one read, and which one is
        # present is decisive rather than suggestive.
        rn_old = rn_new = False
        if task.get("rename") and st.get(base):
            old, new = task["rename"]
            found = ge.file_contains(ev["repo_path"], base, rel, [old, new])
            rn_old, rn_new = old in found, new in found

        out.append({
            "repo": repo_name, "path": rel, "via": via,
            "on_base": bool(st.get(base)),
            "tier_present": st.get("tier_present"),
            "tier_absent": st.get("tier_absent"),
            "relocated_to": ev["relocated"].get(rel, []),
            "symbols_present": on_base,
            "symbols_on_older": on_older,
            "older_ref": older_ref,
            "rename_old_present": rn_old,
            "rename_new_present": rn_new,
        })

    for p in task["paths"]:
        head, _, rest = p.partition("/")
        _fact(rest if head == repo_name and rest else p, "path")

    for bn in task["basenames"]:
        for rel in ev["basename_paths"].get(bn.lower(), []):
            _fact(rel, "basename")

    return out
