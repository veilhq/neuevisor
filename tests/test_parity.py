"""Every tool, run against the same fixture tree as the previous core, matches its golden output."""
import unittest

from tests.support import bootstrap, new_run, scenario
from tests.support.allowance import comparable

TOLERANCE = 1e-3
GOLDEN = {g["label"]: g for g in new_run.load_golden()}
NEW = {n["label"]: n for n in new_run.run_all()}


def close(a, b, path="") -> list[str]:
    """Differences between two JSON values, with a tolerance on floats."""
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= TOLERANCE:
            return []
        return [f"{path}: {a!r} != {b!r}"]
    if type(a) is not type(b):
        return [f"{path}: type {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}/{k}: missing on one side")
            else:
                out += close(a[k], b[k], f"{path}/{k}")
        return out
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path}: length {len(a)} != {len(b)}"]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in close(x, y, f"{path}[{i}]")]
    return [] if a == b else [f"{path}: {a!r} != {b!r}"]


class ParityTests(unittest.TestCase):
    def test_every_step_present(self):
        self.assertEqual([s[0] for s in scenario.STEPS], list(GOLDEN))
        self.assertEqual(list(GOLDEN), list(NEW))

    def test_steps_match_golden(self):
        for label, gold in GOLDEN.items():
            with self.subTest(step=label):
                diffs = close(comparable(label, gold["result"]), comparable(label, NEW[label]["result"]))
                self.assertEqual(diffs, [], f"{label}: {diffs[:5]}")

    def test_created_files_extend_old_text(self):
        gold, new = GOLDEN["tree_final"]["result"], NEW["tree_final"]["result"]
        self.assertEqual(set(gold), set(new))
        checked = 0
        for rel, entry in gold.items():
            if "text" in entry and entry["sha1"] != new[rel]["sha1"]:
                checked += 1
                self.assertTrue(new[rel]["text"].startswith(entry["text"].rstrip()), rel)
        self.assertGreaterEqual(checked, 3)

    def test_semantic_results_real(self):
        for label in sorted(scenario.SEMANTIC):
            self.assertTrue(NEW[label]["result"], label)

    def test_no_exceptions(self):
        for label, n in NEW.items():
            self.assertNotIn("exception", n["result"] if isinstance(n["result"], dict) else {}, label)


if __name__ == "__main__":
    unittest.main()
