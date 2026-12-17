"""Run the previous core from a temp copy of its folder; the original is never imported."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import fixture_tree

SOURCE_ROOT = Path(__file__).resolve().parents[3]  # the content root that holds the old folder
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", "site", "docs", "data", "learn")


def prepare(dest: Path, n_docs: int = 36) -> Path:
    """Build a fixture tree at dest and copy the old core plus shared kit into it."""
    root = fixture_tree.build_tree(dest, n_docs=n_docs)
    old = root / ".hypervisor"
    src = SOURCE_ROOT / ".hypervisor"
    for sub in ("hv_mcp", "site_utils", "tools"):
        shutil.copytree(src / sub, old / sub, ignore=IGNORE)
    (old / "config").mkdir(parents=True, exist_ok=True)
    (old / "state").mkdir(parents=True, exist_ok=True)
    fixture_tree.seed_registry(old / "config")
    (old / "state" / "work-item-counter.json").write_text(json.dumps({"next_id": 100}), encoding="ascii")
    shutil.copytree(SOURCE_ROOT / ".hyperkit", root / ".hyperkit", ignore=IGNORE)
    return root


def run_capture(dest: Path, out_json: Path, python: str) -> None:
    root = prepare(dest)
    driver = Path(__file__).with_name("old_driver.py")
    shutil.copyfile(driver, root / "_old_driver.py")
    shutil.copyfile(Path(__file__).with_name("scenario.py"), root / "_scenario.py")
    shutil.copyfile(Path(__file__).with_name("freeze.py"), root / "_freeze.py")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="ascii")
    subprocess.run([python, "-B", str(root / "_old_driver.py"), str(out_json)], cwd=root, env=env, check=True)
