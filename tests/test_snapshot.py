"""Catalog snapshot: save and load round trip, guards against stale or foreign files, and the background refresh."""
import json
import unittest

from tests.support import bootstrap

import config
from core.docs import catalog, live, snapshot
from core.docs.backlinks import get_backlinks_for

A = "notes/snap-a.md"
B = "notes/snap-b.md"


def write(rel, text):
    path = bootstrap.WORKSPACE / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Snapshot(unittest.TestCase):
    def setUp(self):
        write(A, "# Snap A\n\nSee [B](snap-b.md).\n")
        write(B, "# Snap B\n\nLinked from A.\n")
        catalog.rebuild_index()
        self.assertTrue(snapshot.save())

    def tearDown(self):
        for rel in (A, B):
            (bootstrap.WORKSPACE / rel).unlink(missing_ok=True)
        config.CATALOG_SNAPSHOT_FILE.unlink(missing_ok=True)
        catalog.rebuild_index()

    def test_load_restores_entries_and_backlinks(self):
        expected = catalog.all_entries()
        catalog.install_entries([])
        self.assertTrue(snapshot.load())
        self.assertEqual(catalog.all_entries(), expected)
        self.assertEqual(catalog.entry_for(A)["title"], "Snap A")
        self.assertIn(A, get_backlinks_for(B))

    def test_unchanged_tree_reports_no_changes(self):
        snapshot.load()
        self.assertEqual(snapshot.refresh(), [])

    def test_refresh_reports_and_emits_changed_docs(self):
        snapshot.load()
        write(B, "# Snap B renamed\n")
        (bootstrap.WORKSPACE / A).unlink()
        heard = []
        live.add_change_listener(heard.append)
        try:
            changed = snapshot.refresh()
        finally:
            live._listeners.remove(heard.append)
        self.assertEqual(changed, sorted([A, B]))
        self.assertEqual(sorted(heard), sorted([A, B]))
        self.assertEqual(catalog.entry_for(B)["title"], "Snap B renamed")
        saved = json.loads(config.CATALOG_SNAPSHOT_FILE.read_text(encoding="utf-8"))
        self.assertNotIn(A, [e["path"] for e in saved["entries"]])

    def test_snapshot_for_another_root_is_ignored(self):
        data = json.loads(config.CATALOG_SNAPSHOT_FILE.read_text(encoding="utf-8"))
        data["root"] = str(bootstrap.TMP / "elsewhere")
        config.CATALOG_SNAPSHOT_FILE.write_text(json.dumps(data), encoding="utf-8")
        self.assertFalse(snapshot.load())

    def test_corrupt_or_missing_snapshot_is_ignored(self):
        before = catalog.all_entries()
        config.CATALOG_SNAPSHOT_FILE.write_text("{not json", encoding="utf-8")
        self.assertFalse(snapshot.load())
        config.CATALOG_SNAPSHOT_FILE.unlink()
        self.assertFalse(snapshot.load())
        self.assertEqual(catalog.all_entries(), before)

    def test_changed_paths(self):
        before = [{"path": "a", "title": "A"}, {"path": "b", "title": "B"}]
        after = [{"path": "b", "title": "B2"}, {"path": "c", "title": "C"}]
        self.assertEqual(snapshot.changed_paths(before, after), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
