"""Convention tables as the previous core hard-coded them, used only to report drift."""

LEGACY_REQUIRED = {
    "idea": ["problem", "concept", "rough solution plan", "related"],
    "story": ["overview", "tasks", "implementation notes"],
    "bug": ["overview", "problem", "root cause", "location", "fix", "tasks", "implementation notes"],
    "spike": ["overview", "question", "time-box", "findings", "recommendation", "tasks",
              "implementation notes"],
    "adr": ["context", "decision", "rationale", "related"],
}
LEGACY_STATUSES = ["Planned", "In Progress", "Complete"]
LEGACY_HORIZONS = ["Sprint", "Sprint+1", "Sprint+2", "Sprint+3", "Backlog"]
LEGACY_TRANSITIONS = {"Planned": {"In Progress", "Complete"}, "In Progress": {"Complete"}, "Complete": set()}

# Where the template file wins over the legacy table, as (kind, added, removed).
EXPECTED_DRIFT = {
    "idea": {"added": ["key questions"], "removed": ["related"]},
    "story": {"added": ["acceptance criteria"], "removed": []},
    "bug": {"added": ["acceptance criteria", "testing"], "removed": []},
    "spike": {"added": ["acceptance criteria"], "removed": []},
    "adr": {"added": ["consequences", "references"], "removed": ["related"]},
}
