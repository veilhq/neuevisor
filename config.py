"""Every path, port and state location for Neuevisor, resolved once at import."""

import os
import sys
from pathlib import Path

# Keep imports from writing bytecode next to sibling apps' source.
sys.dont_write_bytecode = True

APP_DIR = Path(__file__).resolve().parent


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).resolve() if value else default


def _default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Neuevisor"


# Workspace root: the folder of documents Neuevisor reads and writes.
WORKSPACE_ROOT = _env_path("NEUEVISOR_WORKSPACE_ROOT", APP_DIR.parent)
# The folder that holds the sibling repositories the documents refer to.
REPOS_ROOT = WORKSPACE_ROOT.parent
# Design system package, consumed by sibling path.
HYPERKIT_DIR = _env_path("NEUEVISOR_HYPERKIT_DIR", (APP_DIR / ".." / ".hyperkit").resolve())
HYPERKIT_PYTHON_DIR = HYPERKIT_DIR / "python"
TEMPLATES_DIR = _env_path("NEUEVISOR_TEMPLATES_DIR", WORKSPACE_ROOT / "templates")
# Built-in templates, used for any convention template the templates folder does not have.
DEFAULT_TEMPLATES_FILE = APP_DIR / "core" / "conventions" / "default_templates.json"

# Shell assets and the generated shell page.
ASSETS_DIR = APP_DIR / "assets"
VENDOR_DIR = ASSETS_DIR / "vendor"
MERMAID_FILE = VENDOR_DIR / "mermaid.min.js"
GENERATED_SHELL_FILE = APP_DIR / "generated_html.py"
ICON_FILE = ASSETS_DIR / "brand" / "neuevisor-box.ico"
APP_USER_MODEL_ID = "Hyper.Neuevisor"
BRAND_ICON_FILE = ASSETS_DIR / "brand" / "nv-icon.svg"

# Per-user data folder: the installed app folder stays read-only.
DATA_DIR = _env_path("NEUEVISOR_DATA_DIR", _default_data_dir())
VENV_DIR = DATA_DIR / "venv"
INDEX_DIR = DATA_DIR / "index"
STATE_DIR = DATA_DIR / "state"
LOG_DIR = DATA_DIR / "logs"
# The ecosystem's shared app log folder, read by the Logs view.
WORKSPACE_LOG_DIR = _env_path("NEUEVISOR_WORKSPACE_LOG_DIR", WORKSPACE_ROOT / ".logs")
REGISTRY_DIR = DATA_DIR / "registry"
PREFERENCES_FILE = DATA_DIR / "preferences.json"
UI_STATE_FILE = STATE_DIR / "ui-state.json"
# The catalog as of the last rebuild, so the window opens before the docs are read again.
CATALOG_SNAPSHOT_FILE = STATE_DIR / "catalog-snapshot.json"

INDEX_DB_FILE = INDEX_DIR / "rag.db"
TAGS_FILE = REGISTRY_DIR / "tags.json"
PROJECTS_FILE = REGISTRY_DIR / "projects.json"
WORK_ID_FILE = STATE_DIR / "work-item-counter.json"
HEALTH_FILE = STATE_DIR / "health-history.json"
INDEX_FILE = WORKSPACE_ROOT / "_index.md"
# Folder of reference sheets (tables of codes and commands) that the command bar can copy from.
REFERENCE_FOLDER = "reference"

# Write limits and locations for the editor, scratch journal and drop import.
MAX_DOC_BYTES = 2 * 1024 * 1024
MAX_IMPORT_BYTES = 1024 * 1024
SCRATCH_FOLDER = ".scratch"
IMPORT_FOLDER = ".external"

# One-line descriptions shown under a top-level folder's title on its directory page.
FOLDER_DESCRIPTIONS = {
    "": "Work items, research, and references for the workspace",
    "context": "Project overviews, architecture docs, and high-level references",
    "diagrams": "ERDs, system flows, and visual documentation",
    "work": "Actionable work items - design, acceptance criteria, tasks, and PR notes in one document",
    "ideas": "Lightweight concept capture for someday/maybe items",
    "patterns": "Reusable architectural patterns and proven solutions",
    "reference": "Quick-lookup cheatsheets, syntax tables, and code snippets",
    "research": "Technical investigations, comparisons, and ADRs",
    "templates": "Boilerplate starting points for new documents",
    "analysis": "Progress analysis, PR reviews, and milestone assessments",
    "notes": "Structured meeting and session notes authored in Hypernote",
    "releases": "Release changelogs - manual deploy actions and test scope for each QA to PROD push",
    ".scratch": "Daily scratch journal - quick time-stamped notes",
    ".external": "External documents, vendor investigations, and third-party references",
    "goals": "Multi-session agent goals - milestones, dated check-ins, and a closing report",
    "prototypes": "Single-file interactive proofs of concept",
}

# Launcher tile marks: SVG files of the sibling apps, read by the launcher (missing files are skipped).
APP_MARKS = {
    "neuevisor": ASSETS_DIR / "brand" / "nv-mark.svg",
    "hyperagent": WORKSPACE_ROOT / ".hyperagent" / "assets" / "hyperagent.svg",
    "hypernote": WORKSPACE_ROOT / ".hypernote" / "assets" / "hypernote.svg",
    "hypereye": WORKSPACE_ROOT / ".hypereye" / "assets" / "hypereye.svg",
    "hyperbridge": WORKSPACE_ROOT / ".hypervisor" / "assets" / "SVG" / "BRIDGE2.svg",
    "hyperfield": WORKSPACE_ROOT / ".hyperfield" / "assets" / "hyperfield.svg",
    "hyperline": WORKSPACE_ROOT / ".hypervisor" / "assets" / "SVG" / "hyperline.svg",
    "hypercycle": WORKSPACE_ROOT / ".hypercycle" / "assets" / "icons" / "hypercycle.svg",
    "launchdev": WORKSPACE_ROOT / ".hypervisor" / "assets" / "SVG" / "launchdev.svg",
}
# The dev environment launcher the LaunchDev tile opens in a new console.
LAUNCH_DEV_SCRIPT = _env_path("NEUEVISOR_LAUNCH_DEV_SCRIPT", REPOS_ROOT / "launch.cmd")

# Localhost index service. Bound to loopback only.
INDEX_SERVICE_HOST = "127.0.0.1"
INDEX_SERVICE_PORT = int(os.environ.get("NEUEVISOR_INDEX_PORT", "8738"))
# Written by the running index service (pid, port, MCP URL) so other apps can find the visor MCP endpoint.
VISOR_LOCK_FILE = STATE_DIR / "visor-service.json"
