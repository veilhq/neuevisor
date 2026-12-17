"""Work item package: audit, claims, task progress, sprint rollover, blame and task parsing."""
import unittest

from tests.support import bootstrap

import config
from core.docs.catalog import rebuild_index
from core.workitems.audit import audit_work_item
from core.workitems.blame import build_location_section
from core.workitems.claims import validate_work_item_claims
from core.workitems.sprint import end_sprint
from core.workitems.task_parse import extract_task_refs, extract_tasks
from core.workitems.task_progress import check_task_progress

SLUG = "access-control-story-1"


class Setup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rebuild_index()


class Audit(Setup):
    def test_clean_story_passes(self):
        res = audit_work_item(SLUG)
        self.assertTrue(res["clean"])
        self.assertEqual(res["summary"]["total_findings"], 0)
        self.assertEqual(res["path"], f"work/to-do/{SLUG}.md")

    def test_missing_item_is_an_error(self):
        self.assertIn("not found", audit_work_item("no-such-item")["error"])


class Claims(Setup):
    def test_claims_are_checked_without_writing(self):
        path = config.WORKSPACE_ROOT / "work" / "to-do" / f"{SLUG}.md"
        before = path.read_bytes()
        res = validate_work_item_claims(SLUG, apply_updates=False)
        self.assertTrue(res["clean"])
        self.assertEqual(res["claims_checked"], 1)
        self.assertEqual(path.read_bytes(), before)


class TaskProgress(Setup):
    def test_tasks_without_file_references_are_unassessable(self):
        res = check_task_progress(SLUG, fetch=False, max_age_days=30)
        self.assertTrue(res["ok"])
        self.assertEqual(res["coverage"]["tasks_total"], 2)
        self.assertEqual(res["coverage"]["unassessable"], 2)
        self.assertEqual(res["actionable_lines"], [])

    def test_task_parsing(self):
        refs = extract_task_refs("Update `api/views.py` and remove helpers.py")
        self.assertIn("api/views.py", refs["paths"])
        tasks = extract_tasks("# T\n\n## Tasks\n\n- [x] Done api/a.py\n- [ ] Open api/b.py\n")
        self.assertEqual([t["checked"] for t in tasks], [True, False])


class Sprint(Setup):
    def test_end_sprint_rolls_horizons_and_reports_files(self):
        res = end_sprint()
        self.assertTrue(res["success"])
        self.assertEqual(res["files_updated"], len(res["affected_files"]))
        self.assertIn("Sprint+1 -> Sprint", res["summary"])


class Blame(unittest.TestCase):
    def test_no_location_is_reported_unavailable(self):
        self.assertIn("unavailable", build_location_section(None, None))


if __name__ == "__main__":
    unittest.main()
