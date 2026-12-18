"""Descriptions of the visor tools that write documents or tags, keyed by tool name."""

DOCS = {
    "add_tag": """\
Add a new tag to the canonical registry.

Args:
    name: Tag name (must be lowercase, kebab-case, no duplicates).
    category: One of: application, technology, domain.
    description: Optional description of what this tag refers to.

Returns:
    Confirmation with the tag details, or error if validation fails.
""",
    "create_document": """\
Create a new hyperspace document with full convention enforcement.

For work-items, read the affected code in full before calling this: open each file,
its callers, and the nearest analogous feature, then choose the smallest change that
fits the existing architecture. Reuse existing mechanisms; every new model, service,
endpoint, or abstraction needs a stated reason the existing one cannot do the job.

Args:
    type: Document type - work-item, idea, document, adr.
    title: Document title.
    tags: List of tags (validated against canonical registry).
    description: One-liner description (shown under H1 and in index).
    project: Project name (required for work-items, validated against registry).
    doc_type: Personal or Professional (default Professional).
    directory: Target subdirectory (required for type='document', e.g. 'research/rbac', 'context').
    overview: User story / overview text (required for work-items).
    design: Technical design content (optional, work-items). State what the code does
        today from what you read, then the change path; unread locations belong in open_questions.
    acceptance_criteria: Dict of {section_name: [criteria_list]} (optional, work-items).
    tasks: List of task descriptions (optional, work-items).
    open_questions: List of unresolved implementation questions - scoping ambiguities,
        decisions that need to be made before coding starts (optional, work-items).
        Rendered as a dedicated '## Open Questions' section between Tasks and
        Implementation Notes so they're visible before work begins.
    concept: Freeform concept text (required for ideas).
    key_questions: List of open questions to explore (optional, ideas).
    solution_plan: High-level approach or implementation sketch (optional, ideas).
    content: Main content body (required for type='document').
    related: List of markdown links to related docs (optional).
    number: ADR number (required for type='adr').
    context_text: ADR context section (required for type='adr').
    decision: ADR decision statement (required for type='adr').
    rationale: ADR rationale (required for type='adr').
    consequences: ADR consequences (optional).
    problem: What's broken or missing (optional for ideas, required for kind='bug').
    root_cause: Root cause analysis (optional, kind='bug').
    fix: Fix description (optional, kind='bug').
    testing: Verification steps (optional, kind='bug').
    recommendations: Recommended next step (optional, kind='spike').
    kind: Work-item kind - story (default), spike (time-boxed research), or bug.
        Each kind renders its own sections; all share the ID sequence, Status,
        Horizon, and Assignee.
    feature: Name of the feature the work item belongs to (required for work-items).
        The overview must mention it by name and say how the item contributes to it.
    location_file: File where a bug lives, absolute or relative to the workspace root
        (optional, kind='bug'). With location_lines, git blame is captured into the
        Location section at creation time.
    location_lines: Line or inclusive range such as '120' or '120-135' (optional, kind='bug').
    question: The question a spike answers (required for kind='spike').
    time_box: How long the spike may run, such as '2 days' (required for kind='spike').
    findings: What the spike found (optional, kind='spike').
    assignee: Full name of the person assigned (defaults to Josh Wooten). Work-items only.
    horizon: Sprint planning horizon - Sprint, Sprint+1, Sprint+2, Sprint+3, or Backlog
        (default Backlog). Work-items only.

Returns:
    Created file path and confirmation, or error details.
""",
    "update_document": """\
Update metadata fields on an existing document.

Only the fields passed will be changed. Always bumps 'Updated' timestamp.
Validates status transitions, tags, and project names.

Args:
    path: Relative path to the document (e.g., 'work/to-do/my-item.md').
    status: New status value (validates transition from current).
    tags: New tag list (replaces existing, validated against registry).
    project: New project name (validated against registry).
    doc_type: New Type value (Personal or Professional).
    assignee: Full name of assignee. Pass empty string to clear.
    horizon: Sprint planning horizon - Sprint, Sprint+1, Sprint+2, Sprint+3, or Backlog.

Returns:
    Confirmation with updated fields, or error.
""",
    "move_work_item": """\
Move a work item from to-do to done (mark as complete).

Atomically: sets status to Complete, moves file to done/, rewrites backlinks,
and regenerates _index.md.

Args:
    slug: The filename (without .md) of the work item in work/to-do/,
          OR a work item ID (e.g., 'WI-<n>').

Returns:
    Confirmation with new path and any updated backlinks.
""",
    "end_sprint": """\
End the current sprint - cascade all work item Horizon values forward.

Reads all open work items in work/to-do/, applies the sprint cascade:
- Sprint items that are still open remain Sprint (rolled over)
- Sprint+1 becomes Sprint
- Sprint+2 becomes Sprint+1
- Sprint+3 becomes Sprint+2
- Backlog remains Backlog
- Completed items (in done/) are unaffected

This is a stateless operation - no sprint counter is tracked.

Returns:
    Summary of how many items were moved per horizon slot.
""",
    "migrate_document": """\
Migrate documents to current schema conventions.

Applies non-destructive fixes to document metadata:
- Renames 'Date:' to 'Created:'
- Converts bold metadata (**Key:**) to dash-prefixed format
- Adds missing 'Updated:' field (defaults to Created value)
- Adds missing 'Created:' from file timestamp
- Normalizes dates to YYYY-MM-DDTHH:MM format
- Reorders metadata to canonical order

Never modifies content sections - only structural metadata.

Args:
    path: Relative path to a document, or "all" for batch mode. Default "all".
    dry_run: If True, preview changes without writing. Default True.

Returns:
    Single mode: changes list and old/new metadata diff.
    Batch mode: summary counts, change breakdown, and per-file results.
""",
}
