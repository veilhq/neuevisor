"""Writes: checked atomic save, checkbox and status writeback, scratch, import, delete, create."""
import os
import unittest
from datetime import datetime
from unittest import mock

from tests.support import bootstrap

import config
from core.crud.compose import create_from_title
from core.docs import catalog, scratch, write
from core.index import corpus
from core.docs.import_doc import import_markdown, safe_name
from core.docs.organize import delete_doc, move_done, set_tags
from core.docs.safe_path import PathRejected
from core.docs.writeback import save_doc, set_status, toggle_task

ROOT = config.WORKSPACE_ROOT
SAMPLE = "- Created: 2026-01-01T00:00\n- Updated: 2026-01-01T00:00\n- Status: Planned\n\n# T\n\n- [ ] one\n- [x] two\n"


def put(rel, text=SAMPLE):
    full = ROOT / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(text.encode("utf-8"))
    return rel


class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog.rebuild_index()


class Save(Setup):
    def test_save_round_trip_and_hash_moves(self):
        rel = put("notes/w-save.md")
        opened = write.read_for_edit(rel)
        res = write.save(rel, opened["text"] + "more\n", opened["hash"])
        self.assertTrue(res["ok"])
        self.assertEqual(write.read_for_edit(rel)["hash"], res["hash"])
        self.assertTrue((ROOT / rel).read_text(encoding="utf-8").endswith("more\n"))

    def test_changed_file_is_a_conflict_unless_forced(self):
        rel = put("notes/w-conflict.md")
        opened = write.read_for_edit(rel)
        put(rel, "changed elsewhere\n")
        res = write.save(rel, "mine\n", opened["hash"])
        self.assertTrue(res["conflict"])
        self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), "changed elsewhere\n")
        self.assertTrue(write.save(rel, "mine\n", opened["hash"], force=True)["ok"])

    def test_interrupted_save_leaves_the_original(self):
        rel = put("notes/w-atomic.md")
        opened = write.read_for_edit(rel)
        with mock.patch("os.replace", side_effect=OSError("boom")):
            res = write.save(rel, "half\n", opened["hash"])
        self.assertIn("error", res)
        self.assertEqual((ROOT / rel).read_text(encoding="utf-8"), SAMPLE)
        self.assertEqual([p for p in (ROOT / "notes").iterdir() if p.suffix == ".tmp"], [])

    def test_paths_are_checked(self):
        for bad in ("../x.md", "/abs.md", "notes/x.txt", "C:/x.md", "a/../../b.md"):
            with self.assertRaises(PathRejected):
                write.save(bad, "x", None)
            with self.assertRaises(PathRejected):
                write.read_for_edit(bad)

    def test_size_cap(self):
        rel = put("notes/w-cap.md")
        with mock.patch.object(config, "MAX_DOC_BYTES", 10):
            self.assertIn("error", write.save(rel, "x" * 11, write.read_for_edit(rel)["hash"]))


class Writeback(Setup):
    def test_toggle_task_edits_only_that_line(self):
        rel = put("notes/w-task.md")
        h = write.read_for_edit(rel)["hash"]
        res = toggle_task(rel, 6, True, h)
        self.assertTrue(res["ok"])
        text = (ROOT / rel).read_text(encoding="utf-8")
        self.assertIn("- [x] one\n- [x] two\n", text)
        self.assertNotIn("- Updated: 2026-01-01T00:00", text)
        self.assertTrue(toggle_task(rel, 7, False, res["hash"])["ok"])
        self.assertIn("- [ ] two", (ROOT / rel).read_text(encoding="utf-8"))

    def test_toggle_refuses_stale_hash_and_non_task_lines(self):
        rel = put("notes/w-task2.md")
        h = write.read_for_edit(rel)["hash"]
        self.assertIn("error", toggle_task(rel, 4, True, h))
        put(rel, SAMPLE + "x\n")
        self.assertTrue(toggle_task(rel, 6, True, h)["conflict"])

    def test_status_change_and_refused_transition(self):
        rel = put("notes/w-status.md")
        h = write.read_for_edit(rel)["hash"]
        res = set_status(rel, "In Progress", h)
        self.assertTrue(res["ok"])
        self.assertIn("- Status: In Progress", (ROOT / rel).read_text(encoding="utf-8"))
        before = (ROOT / rel).read_bytes()
        res = set_status(rel, "Nonsense", res["hash"])
        self.assertIn("Cannot transition", res["error"])
        self.assertEqual((ROOT / rel).read_bytes(), before)

    def test_complete_moves_a_work_item_to_done(self):
        rel = put("work/to-do/w-finish.md")
        res = set_status(rel, "Complete", write.read_for_edit(rel)["hash"])
        self.assertEqual(res["new_path"], "work/done/w-finish.md")
        self.assertFalse((ROOT / rel).exists())
        self.assertIn("- Status: Complete", (ROOT / res["new_path"]).read_text(encoding="utf-8"))


class Scratch(Setup):
    def test_scratch_creates_today_once_and_stamps_a_fresh_entry(self):
        when = datetime(2026, 3, 4, 9, 5)
        opened = scratch.open_today(when)
        self.assertEqual(opened["path"], ".scratch/2026-03-04.md")
        self.assertEqual(opened["entry"], "\n## 09:05\n\n")
        first = write.read_for_edit(opened["path"])
        again = scratch.open_today(datetime(2026, 3, 4, 17, 30))
        self.assertEqual(write.read_for_edit(again["path"])["hash"], first["hash"])
        self.assertEqual(again["entry"], "\n## 17:30\n\n")
        self.assertIsNotNone(catalog.entry_for(opened["path"]))

    def test_saved_scratch_is_reindexed_and_indexable(self):
        opened = scratch.open_today(datetime(2026, 3, 5, 8, 0))
        cur = write.read_for_edit(opened["path"])
        with mock.patch("core.service.client.reindex") as reindex:
            res = save_doc(opened["path"], cur["text"] + opened["entry"] + "idea about kettles\n", cur["hash"])
        self.assertTrue(res["ok"])
        reindex.assert_called_with(paths=[opened["path"]])
        self.assertTrue(corpus.is_indexable(opened["path"]))


class Import(Setup):
    def test_import_defaults_to_the_external_folder_and_never_overwrites(self):
        a = import_markdown("Notes (v2).md", "# a\n")
        b = import_markdown("Notes (v2).md", "# b\n")
        self.assertEqual(a["path"], ".external/Notes -v2.md")
        self.assertNotEqual(a["path"], b["path"])
        self.assertEqual((ROOT / a["path"]).read_text(encoding="utf-8"), "# a\n")

    def test_import_refuses_other_types_big_files_and_escapes(self):
        self.assertIn("error", import_markdown("pic.png", "x"))
        self.assertIn("error", import_markdown("a.md", "x" * (config.MAX_IMPORT_BYTES + 1)))
        self.assertIn("error", import_markdown("a.md", "x", "../outside"))
        self.assertIn("error", import_markdown("a.md", "x", "C:/outside"))
        self.assertEqual(safe_name("..\\..\\evil name.md"), "evil name.md")

    def test_import_into_a_chosen_folder(self):
        self.assertEqual(import_markdown("a.md", "x", "research")["path"], "research/a.md")


class Organize(Setup):
    def test_delete_removes_file_and_catalog_entry(self):
        rel = put("notes/w-delete.md")
        catalog.refresh_single(rel)
        self.assertTrue(delete_doc(rel)["ok"])
        self.assertFalse((ROOT / rel).exists())
        self.assertIsNone(catalog.entry_for(rel))
        self.assertIn("error", delete_doc(rel))
        with self.assertRaises(PathRejected):
            delete_doc("../x.md")

    def test_tags_and_unknown_tags(self):
        res = create_from_title("idea", "tag target")
        self.assertTrue(set_tags(res["path"], ["portal"]).get("success"))
        self.assertIn("error", set_tags(res["path"], ["not-a-tag-xyz"]))

    def test_tags_conflict_on_a_stale_hash(self):
        res = create_from_title("idea", "tag stale")
        self.assertTrue(set_tags(res["path"], ["portal"], "0" * 64).get("conflict"))
        fresh = write.read_for_edit(res["path"])["hash"]
        self.assertTrue(set_tags(res["path"], ["portal"], fresh).get("success"))

    def test_import_rejects_a_non_string_folder(self):
        self.assertIn("error", import_markdown("a.md", "x", 5))

    def test_non_utf8_file_is_not_opened_for_edit(self):
        res = create_from_title("idea", "latin one")
        (config.WORKSPACE_ROOT / res["path"]).write_bytes(b"caf\xe9")
        self.assertIn("error", write.read_for_edit(res["path"]))

    def test_move_done_only_for_todo(self):
        self.assertIn("error", move_done("notes/w-save.md"))


class Create(Setup):
    def test_each_kind_builds_a_document_from_its_template(self):
        for kind, folder in (("work-item", "work/to-do"), ("idea", "ideas"), ("research", "research")):
            res = create_from_title(kind, f"Fresh {kind} thing")
            self.assertTrue(res.get("success"), res)
            self.assertTrue(res["path"].startswith(folder + "/"))
            self.assertTrue((ROOT / res["path"]).is_file())
            self.assertIsNotNone(catalog.entry_for(res["path"]))

    def test_bad_input(self):
        self.assertIn("error", create_from_title("work-item", "  "))
        self.assertIn("error", create_from_title("nope", "x"))


class Isolation(unittest.TestCase):
    def test_writes_stay_in_the_temp_tree(self):
        real = config.APP_DIR.parent.resolve()
        self.assertNotEqual(ROOT.resolve(), real)
        self.assertFalse(ROOT.resolve().is_relative_to(real))


if __name__ == "__main__":
    unittest.main()
