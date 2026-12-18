"""Descriptions of the visor read and insight tools, keyed by tool name."""

DOCS = {
    "search_hyperspace": """\
Search hyperspace documents by text, tags, and/or type.

Args:
    query: Text to search in titles, descriptions, and snippets (optional).
    tags: Filter by tags - results must contain ALL specified tags (optional).
    type: Filter by document type: work-item, idea, research, context, pattern, etc. (optional).
    limit: Maximum results to return (default 20).

Returns:
    Structured list of matching documents with path, title, tags, dates, type, status, snippet.
""",
    "recent_activity": """\
Get recently created or updated documents.

Args:
    days: Number of days to look back (default 7).

Returns:
    Documents sorted by most recent activity (updated or created date).
""",
    "get_work_items": """\
Get work items, optionally filtered by status, tags, and/or project.

Args:
    status: Filter by status (Planned, In Progress, Complete). Optional.
    tags: Filter by tags - results must contain ALL specified tags. Optional.
    project: Filter by project name. Optional.

Returns:
    Work item summaries with path, title, status, tags, project, dates, and work_id (e.g., 'WI-<n>').
""",
    "semantic_search": """\
Search hyperspace documents by meaning - finds conceptually related
content even when exact keywords don't match. Use this when looking for
'how does X work', 'what was decided about Y', or 'anything related to Z'.
Use search_hyperspace instead for exact tag/title filtering.

Hybrid retrieval: dense embedding similarity (sqlite-vec) fused with keyword
search (FTS5: stemmed, title/section/body weighted) via Reciprocal Rank
Fusion. The top candidates are rescored by a cross-encoder, then
MMR-reranked for diversity. A query that is just a work item ID (e.g.
'WI-<n>') returns that document's chunks first. While the models load,
keyword and exact-ID search answer instead.

Args:
    query: Natural language question or topic to search for.
    top_k: Maximum results to return (default 5).
    tags: Filter by tags - results must contain ALL specified tags (optional).
    doc_type: Filter by document type: work-item, idea, research, context, etc. (optional).
    project: Filter by project name (optional).
    source_type: Filter by source type: 'doc' (authored docs) or 'kb' (agent knowledge bank) (optional).

Returns:
    List of matching chunks with: content, path, title, section, similarity
    score, doc_type, tags, updated date. Results are ordered by relevance
    with diversity enforced. Each result also carries a confidence signal:
    'rerank_score' (0-1 cross-encoder relevance, null if the reranker is
    unavailable), 'confidence' ('high' or 'low'), and 'below_floor' (true
    when the chunk scored under the relevance floor). If every result is
    low confidence, the corpus likely has no good answer; say so rather
    than presenting the results as findings. 'matched_by' is 'vector',
    'keyword', or 'id' (exact work item ID lookup).
""",
    "get_tags": """\
Get the canonical tag registry with usage counts.

Returns:
    Dictionary with 'tags' list (name, category, description, count) and 'total_documents'.
""",
    "validate_document": """\
Validate a hyperspace document (or all documents) against conventions.

Args:
    path: Relative path to a document, or "all" to validate everything.
          Empty string also triggers batch validation.

Returns:
    Violations with rule names, messages, and line numbers. For batch mode,
    returns a summary with totals and top issues.
""",
    "audit_work_item": """\
Comprehensive reality check for a work item against the codebase and conventions.

Runs four layers of verification:
1. Claim verification - checks file/line references in Design, Implementation
   Notes, Tasks, and Acceptance Criteria against the actual codebase. Detects
   missing files, stale line references, and line drift from edits.
2. Pattern conformance - checks whether proposed new infrastructure (models,
   tables, signals, services) aligns with existing codebase patterns. Flags
   when the target app already has established patterns the design should use.
3. Steering compliance - checks whether design decisions reference existing
   infrastructure and justify divergence when proposing something new.
4. Open questions resolution - extracts unresolved questions from the
   ## Open Questions section and searches the codebase for evidence that
   may help answer them. Reports which questions have codebase evidence
   and what was found.

All findings are advisory - heuristic pattern matching, not proof. This tool
never modifies documents or marks tasks complete.

Args:
    slug: The filename (without .md) of the work item in work/to-do/ or
          work/done/, OR a work item ID (e.g., 'WI-<n>').

Returns:
    Structured audit results with findings grouped by category (claims,
    pattern_conformance, steering_compliance, open_questions), counts, and
    a clean/not-clean verdict.
""",
    "validate_work_item_claims": """\
Sweep a work item's claims against the actual codebase and surface gaps.

Checks file/line references in Implementation Notes, Tasks, and Acceptance
Criteria against the real repos (resolved from paths like
'cyber-portal/api/apps/views.py' relative to the workspace root). Detects
missing files, stale line references, and lines that likely drifted from
edits. Also flags unchecked tasks whose described behavior already appears
to exist in the codebase, as an open question for human review.

This is heuristic pattern-matching against source, not proof - it never
auto-completes a task or removes an acceptance criterion. Findings are
always advisory. Defaults to dry-run (apply_updates=False); pass True to
write findings into the document's Implementation Notes section.

Args:
    slug: The filename (without .md) of the work item in work/to-do/ or
          work/done/, OR a work item ID (e.g., 'WI-<n>').
    apply_updates: If True, write findings into Implementation Notes and
                   bump Updated. Defaults to False (review before writing).

Returns:
    When clean: {"clean": True, "message": ..., "claims_checked": N}.
    When gaps found: findings grouped by category (file_missing, gaps,
    line_moved, possibly_done_tasks), a summary count, and either a
    diff_preview (dry-run) or confirmation of the applied write.
""",
    "check_task_progress": """\
Report which of a work item's tasks are supported by local git evidence.

Finds branches whose commit author matches the work item's Assignee, then
matches their changed files against the file references in each task. Answers
"has this landed yet?" for work assigned to other people, before any PR
exists - a PR is a completion artifact, so waiting for one means the signal
arrives after it stops being useful.

Two evidence sources, because branch diffs alone are insufficient. Unmerged
branches are diffed against the integration branch. Merged and removed work
is read from tree state instead, since a fully merged branch produces an
empty diff that is indistinguishable from "no work started" - and tree state
additionally survives squash-merges.

Matching keys on basename and backticked symbol rather than the task's stated
path, because files frequently land somewhere other than where the task said
they would. The actual path is reported so the deviation is visible.

Coverage is part of the result and should be read alongside the counts. Only
about 29% of tasks corpus-wide carry a resolvable file reference, so
"5 satisfied" without "17 assessed of 21" invites the wrong conclusion about
the remainder.

Only pushed work is visible to git. A teammate working locally for days
produces no evidence and then appears to jump.

This tool never edits a document. It reports line numbers so a caller can
decide what to change.

Args:
    slug: The filename (without .md) of a work item in work/to-do/ or
          work/done/, OR a work item ID (e.g., 'WI-<n>').
    fetch: Fetch the referenced repos first, in parallel (~1-2s). Set False
           to read whatever refs are already local.
    max_age_days: Age window for candidate branches. Defaults to 30.

Returns:
    assignee and resolved initials, repos_scoped with the basis for that
    scoping, branch_candidates per repo, per-repo ref freshness, coverage
    counts (assessed / unassessable / satisfied / likely / not_found /
    actionable), actionable_lines, and per-task findings each carrying a
    verdict, confidence, cited evidence, and the reasoning behind it.
""",
    "stale_documents": """\
Get documents not updated within the given window, grouped by type.

Args:
    days: Number of days without updates to consider "stale" (default 30).

Returns:
    Documents grouped by type with title, path, last activity date, and days stale.
""",
    "health_report": """\
Run validation and return current health with trend comparison.

Runs a full validation pass, records a health snapshot, then compares
against the previous snapshot to determine trend direction.

Returns:
    Current stats, previous snapshot, trend, docs added, and top remaining issues.
""",
    "tag_analytics": """\
Analyze tag usage patterns: co-occurrence, underused tags, merge candidates.

Returns:
    Summary stats, top co-occurring tag pairs, underused tags, merge candidates,
    and orphaned tags (used in docs but not in registry).
""",
    "session_brief": """\
Get a curated session context summary for starting a productive session.

Returns active work items (with task progress), recent non-work activity,
stale items that may need attention, and recent completions.

Args:
    project: Filter to a specific project (optional). If None, returns cross-project view.

Returns:
    Structured summary with active_work, recent_activity, stale_items,
    recent_completions, planned_items, and summary counts.
""",
    "suggest_next_action": """\
Analyze work landscape and suggest prioritized next actions.

Identifies:
- Work items with all tasks done (ready to complete)
- Items In Progress but untouched 7+ days (possibly blocked)
- Items with partial progress but stale (ready to resume)
- Ideas with sufficient research (ready to promote)
- Planned items with related research (ready to start)

Returns:
    Prioritized list of suggestions with action type, reasoning, and paths.
""",
    "context_for_work_item": """\
Get a work item plus all linked and related documents in one call.

Traverses the backlink graph and tag relationships to deliver full context
as a structured package - replacing 5-8 individual file reads.

Args:
    slug: The filename (without .md) of the work item, OR a work item ID (e.g., 'WI-<n>').
          Searches both to-do/ and done/.

Returns:
    Work item content, outlinked docs, backlinks, related-by-tags docs, and stats.
""",
    "get_schema_changelog": """\
Get the schema changelog showing when conventions changed.

Returns:
    Version history with dates and changes, current conventions, and canonical field order.
""",
    "suggest_tags": """\
Suggest tags from the registry based on content analysis.

Analyzes text against tag keywords, descriptions, and synonym mappings
to produce confidence-ranked suggestions from the canonical registry.

Args:
    content: Text to analyze - can be a title, description, or body content.

Returns:
    Ranked tag suggestions with confidence scores (0-1) and matching reasons.
""",
    "similar_documents": """\
Find existing documents that overlap with a proposed new document.

Uses three signals: title fuzzy match, tag overlap, and content token overlap.
Returns a recommendation: proceed, review_existing, or likely_duplicate.

Args:
    title: Proposed document title.
    content: Optional body content for deeper comparison.

Returns:
    Similar documents with similarity scores and a clear recommendation.
""",
    "outline_work_item": """\
Generate a structured work item outline from freeform text.

Produces suggested title, tags, project, overview (user story), acceptance
criteria stubs, and task stubs - ready for review before create_document.

Args:
    description: Freeform text describing what needs to be built or fixed.

Returns:
    Complete structured outline with suggestions and similar existing docs.
""",
}
