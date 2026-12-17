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

# Shell assets and the generated shell page.
ASSETS_DIR = APP_DIR / "assets"
VENDOR_DIR = ASSETS_DIR / "vendor"
MERMAID_FILE = VENDOR_DIR / "mermaid.min.js"
GENERATED_SHELL_FILE = APP_DIR / "generated_html.py"
# Hypervisor's theme preferences. Neuevisor only ever reads this file.
HYPERVISOR_PREFERENCES_FILE = _env_path("NEUEVISOR_HYPERVISOR_PREFERENCES",
                                        WORKSPACE_ROOT / ".hypervisor" / "preferences.json")

# Per-user data folder: the installed app folder stays read-only.
DATA_DIR = _env_path("NEUEVISOR_DATA_DIR", _default_data_dir())
VENV_DIR = DATA_DIR / "venv"
INDEX_DIR = DATA_DIR / "index"
STATE_DIR = DATA_DIR / "state"
LOG_DIR = DATA_DIR / "logs"
REGISTRY_DIR = DATA_DIR / "registry"
PREFERENCES_FILE = DATA_DIR / "preferences.json"
UI_STATE_FILE = STATE_DIR / "ui-state.json"

INDEX_DB_FILE = INDEX_DIR / "rag.db"
TAGS_FILE = REGISTRY_DIR / "tags.json"
PROJECTS_FILE = REGISTRY_DIR / "projects.json"
WORK_ID_FILE = STATE_DIR / "work-item-counter.json"
HEALTH_FILE = STATE_DIR / "health-history.json"
INDEX_FILE = WORKSPACE_ROOT / "_index.md"

# Localhost index service. Bound to loopback only.
INDEX_SERVICE_HOST = "127.0.0.1"
INDEX_SERVICE_PORT = int(os.environ.get("NEUEVISOR_INDEX_PORT", "8738"))
