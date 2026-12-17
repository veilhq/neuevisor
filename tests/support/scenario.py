"""Deterministic tool scenario shared by the golden capture and the parity tests."""

WI = "WI" + "-"
WORK_BODY = "Delivers the Search feature so operators can find documents quickly."

# (label, tool, kwargs). Steps run in order against one tree; later steps see earlier writes.
STEPS = [
    ("search_text", "search_hyperspace", {"query": "search", "limit": 50}),
    ("search_tags", "search_hyperspace", {"tags": ["django", "portal"], "limit": 50}),
    ("search_type", "search_hyperspace", {"type": "work-item", "limit": 50}),
    ("search_empty", "search_hyperspace", {"limit": 100}),
    ("recent", "recent_activity", {"days": 3650}),
    ("items_all", "get_work_items", {}),
    ("items_status", "get_work_items", {"status": "Complete"}),
    ("items_project", "get_work_items", {"project": "Curriculum Management"}),
    ("items_tags", "get_work_items", {"tags": ["django"]}),
    ("tags", "get_tags", {}),
    ("add_tag_ok", "add_tag", {"name": "telemetry", "category": "technology", "description": "Usage telemetry"}),
    ("add_tag_dup", "add_tag", {"name": "telemetry", "category": "technology"}),
    ("add_tag_bad", "add_tag", {"name": "Bad_Tag", "category": "technology"}),
    ("validate_all", "validate_document", {"path": ""}),
    ("validate_bad_idea", "validate_document", {"path": "ideas/bad-no-sections.md"}),
    ("validate_bold", "validate_document", {"path": "context/bad-bold-meta.md"}),
    ("validate_wi", "validate_document", {"path": "work/to-do/access-control-story-1.md"}),
    ("audit_story", "audit_work_item", {"slug": "access-control-story-1"}),
    ("audit_bug", "audit_work_item", {"slug": "theme-engine-bug-28"}),
    ("audit_missing", "audit_work_item", {"slug": "no-such-item"}),
    ("claims", "validate_work_item_claims", {"slug": "access-control-story-1", "apply_updates": False}),
    ("claims_spike", "validate_work_item_claims", {"slug": "authentication-spike-2", "apply_updates": False}),
    ("progress", "check_task_progress", {"slug": "access-control-story-1", "fetch": False, "max_age_days": 30}),
    ("create_story", "create_document", {
        "type": "work-item", "title": "Parity story", "tags": ["portal", "search"],
        "project": "Curriculum Management", "feature": "Search", "overview": WORK_BODY,
        "design": "Reuse the existing index.", "tasks": ["Update api/views.py", "Add tests"],
        "acceptance_criteria": {"Behavior": ["Results appear", "Errors are shown"]},
        "open_questions": ["Which ranking?"]}),
    ("create_bug", "create_document", {
        "type": "work-item", "kind": "bug", "title": "Parity bug", "tags": ["portal"],
        "project": "CYBER Range", "feature": "Search", "overview": WORK_BODY,
        "problem": "Search returns nothing.", "root_cause": "Index stale.", "fix": "Rebuild.",
        "testing": "Query again.", "horizon": "Sprint"}),
    ("create_spike", "create_document", {
        "type": "work-item", "kind": "spike", "title": "Parity spike", "tags": ["api"],
        "project": "General System Development", "feature": "Search", "overview": WORK_BODY,
        "question": "Is FTS enough?", "time_box": "2 days", "recommendations": "Yes."}),
    ("create_idea", "create_document", {
        "type": "idea", "title": "Parity idea", "tags": ["search"], "concept": "A new concept.",
        "key_questions": ["How big?"], "solution_plan": "Build small.", "description": "An idea."}),
    ("create_doc", "create_document", {
        "type": "document", "title": "Parity doc", "tags": ["notes"], "directory": "notes",
        "content": "Body text for the parity document.", "description": "A doc."}),
    ("create_adr", "create_document", {
        "type": "adr", "title": "Parity adr", "tags": ["architecture"], "number": 99,
        "context_text": "We need a choice.", "decision": "Choose A.", "rationale": "A is simpler.",
        "consequences": "Less flexibility."}),
    ("create_bad_tag", "create_document", {
        "type": "idea", "title": "Bad tags", "tags": ["nonexistent"], "concept": "x"}),
    ("create_no_feature", "create_document", {
        "type": "work-item", "title": "No feature", "tags": ["portal"],
        "project": "CYBER Range", "overview": "x"}),
    ("update_status", "update_document", {"path": "work/to-do/access-control-story-1.md", "status": "In Progress"}),
    ("update_bad_transition", "update_document", {"path": "work/done/database-migrations-story-4.md", "status": "Not Started"}),
    ("update_meta", "update_document", {"path": "work/to-do/logging-spike-25.md", "tags": ["python", "api"], "horizon": "Sprint+1", "assignee": "Jane Doe"}),
    ("update_bad_project", "update_document", {"path": "work/to-do/logging-spike-25.md", "project": "Nope"}),
    ("move_not_done", "move_work_item", {"slug": "access-control-story-13"}),
    ("move_done", "move_work_item", {"slug": "theme-engine-bug-28"}),
    ("end_sprint", "end_sprint", {}),
    ("stale", "stale_documents", {"days": 20}),
    ("health", "health_report", {}),
    ("tag_analytics", "tag_analytics", {}),
    ("brief", "session_brief", {}),
    ("brief_project", "session_brief", {"project": "CYBER Range"}),
    ("next_action", "suggest_next_action", {}),
    ("context_wi", "context_for_work_item", {"slug": "access-control-story-1"}),
    ("migrate_dry", "migrate_document", {"path": "all", "dry_run": True}),
    ("migrate_one_dry", "migrate_document", {"path": "ideas/bad-no-sections.md", "dry_run": True}),
    ("changelog", "get_schema_changelog", {}),
    ("suggest_tags", "suggest_tags", {"content": "Django REST endpoint for range provisioning with security permissions"}),
    ("similar", "similar_documents", {"title": "File uploads", "content": "Upload files through the portal"}),
    ("outline", "outline_work_item", {"description": "Add a search box to the Range Console that filters labs by tag"}),
    ("semantic_hybrid", "semantic_search", {"query": "how are palettes derived from an accent color", "top_k": 5}),
    ("semantic_id", "semantic_search", {"query": WI + "1", "top_k": 3}),
    ("semantic_filter", "semantic_search", {"query": "range provisioning", "top_k": 5, "doc_type": "idea"}),
    ("semantic_tags", "semantic_search", {"query": "access control", "top_k": 5, "tags": ["django"]}),
    ("tree_final", "__tree__", {}),
]

SEMANTIC = {"semantic_hybrid", "semantic_id", "semantic_filter", "semantic_tags"}


def normalize(obj, root: str):
    """Make a result JSON-safe and independent of the fixture location."""
    import hashlib
    import re
    variants = {root, root.replace("\\", "/"), root.replace("/", "\\")}
    if isinstance(obj, dict):
        return {str(k): normalize(v, root) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalize(v, root) for v in obj]
    if isinstance(obj, set):
        return sorted(normalize(v, root) for v in obj)
    if isinstance(obj, float):
        return round(obj, 4)
    if isinstance(obj, str):
        for v in sorted(variants, key=len, reverse=True):
            obj = obj.replace(v, "<ROOT>")
        obj = re.sub(r"[A-Za-z]:[\\/][^\s\"']*?nv-fixture-[A-Za-z0-9_]+", "<ROOT>", obj)
        return obj.replace("\\", "/")
    if obj is None or isinstance(obj, (bool, int)):
        return obj
    return str(obj)


def tree_digest(workspace) -> dict:
    """Map each markdown file (relative path) to a hash of its text."""
    import hashlib
    out = {}
    for path in sorted(workspace.rglob("*.md")):
        rel = path.relative_to(workspace).as_posix()
        if rel.startswith(".hypervisor/") or rel.startswith(".hyperkit/") or rel.startswith("templates/"):
            continue
        data = path.read_bytes().replace(b"\r\n", b"\n")
        entry = {"sha1": hashlib.sha1(data).hexdigest()}
        if "parity" in rel or "99" in path.name:
            entry["text"] = data.decode("utf-8")
        out[rel] = entry
    return out
