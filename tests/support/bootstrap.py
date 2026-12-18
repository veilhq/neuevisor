"""Import first in a test module: builds a temp tree and points the core at it."""
import atexit
import json
import os
import shutil
import socket
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from tests.support import fixture_tree, freeze  # noqa: E402

TMP = fixture_tree.make_temp_dir("nv-test-")
atexit.register(shutil.rmtree, TMP, True)
N_DOCS = int(os.environ.get("NV_TEST_DOCS", "36"))
WORKSPACE = fixture_tree.build_tree(TMP / "tree", n_docs=N_DOCS)
DATA = TMP / "data"
fixture_tree.seed_registry(DATA / "registry")
(DATA / "state").mkdir(parents=True, exist_ok=True)
(DATA / "state" / "work-item-counter.json").write_text(json.dumps({"next_id": 100}), encoding="ascii")
os.environ["NEUEVISOR_WORKSPACE_ROOT"] = str(WORKSPACE)
os.environ["NEUEVISOR_DATA_DIR"] = str(DATA)
os.environ["NEUEVISOR_TEMPLATES_DIR"] = str(WORKSPACE / "templates")
# A free loopback port, so tests never reach the index service of a running app.
with socket.socket() as _probe:
    _probe.bind(("127.0.0.1", 0))
    os.environ["NEUEVISOR_INDEX_PORT"] = str(_probe.getsockname()[1])
# The shared theme and its legacy source, so tests never touch the real per-user theme.
os.environ["HYPERKIT_THEME_FILE"] = str(TMP / "hyperkit" / "theme.json")
os.environ["HYPERKIT_LEGACY_PREFERENCES"] = str(TMP / "hypervisor-preferences.json")
if os.environ.get("NV_FREEZE", "1") == "1":
    freeze.install()
