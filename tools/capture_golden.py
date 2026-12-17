"""Regenerate tests/golden/old_core.json by running the previous core in a temp copy."""
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from tests.support import fixture_tree, old_core  # noqa: E402


def main() -> int:
    tmp = fixture_tree.make_temp_dir("nv-golden-")
    try:
        out = APP / "tests" / "golden" / "old_core.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        old_core.run_capture(tmp, out, sys.executable)
        print(f"wrote {out}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
