"""Tag and project registries and the work item ID counter."""

import json
import re
from config import PROJECTS_FILE, TAGS_FILE, WORK_ID_FILE


# ---------------------------------------------------------------------------
# Registry loaders
# ---------------------------------------------------------------------------

def load_tags() -> dict:
    """Load tag registry from tags.json."""
    if TAGS_FILE.exists():
        return json.loads(TAGS_FILE.read_text(encoding="utf-8"))
    return {}


def save_tags(tags: dict):
    """Persist tag registry to tags.json."""
    TAGS_FILE.write_text(
        json.dumps(tags, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_projects() -> list[str]:
    """Load valid project names from projects.json."""
    if PROJECTS_FILE.exists():
        data = json.loads(PROJECTS_FILE.read_text(encoding="utf-8"))
        return data.get("projects", [])
    return []


# ---------------------------------------------------------------------------
# Work Item ID Counter
# ---------------------------------------------------------------------------

_WORK_ID_RE = re.compile(r'^WI-?(\d+)$', re.IGNORECASE)


def normalize_work_id(slug: str) -> str | None:
    """Normalize a possible work item ID to canonical 'WI-N' form.

    Accepts case-insensitive input with or without the dash: 'WI-N',
    'wi141', 'Wi-141', 'wi-141' all normalize to 'WI-N'. Returns None
    if the input doesn't match the WI-N pattern at all (i.e. it's a
    plain filename slug, not an ID).
    """
    m = _WORK_ID_RE.match(slug.strip())
    if not m:
        return None
    return f"WI-{m.group(1)}"


def next_work_id() -> str:
    """Allocate and return the next work item ID (e.g., 'WI-N').

    Reads the counter from work-item-counter.json, increments it, and persists.
    Thread-safe for single-process use (MCP server is single-threaded per tool call).
    """
    counter = 1
    if WORK_ID_FILE.exists():
        try:
            data = json.loads(WORK_ID_FILE.read_text(encoding="utf-8"))
            counter = data.get("next_id", 1)
        except (json.JSONDecodeError, OSError):
            counter = 1

    work_id = f"WI-{counter}"

    # Persist incremented counter
    WORK_ID_FILE.write_text(
        json.dumps({"next_id": counter + 1}, indent=2) + "\n",
        encoding="utf-8",
    )

    return work_id


def seed_from_legacy(legacy_config_dir, legacy_state_dir=None) -> list[str]:
    """Copy tags.json, projects.json and the ID counter from the old layout; never overwrites."""
    import shutil
    from pathlib import Path
    copied = []
    pairs = [(Path(legacy_config_dir) / "tags.json", TAGS_FILE),
             (Path(legacy_config_dir) / "projects.json", PROJECTS_FILE)]
    if legacy_state_dir is not None:
        pairs.append((Path(legacy_state_dir) / "work-item-counter.json", WORK_ID_FILE))
    for src, dst in pairs:
        if src.exists() and not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            copied.append(dst.name)
    return copied
