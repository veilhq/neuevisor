"""Insight package: brief, next actions, outline, similar documents, analytics and tag suggestions."""
import unittest

from tests.support import bootstrap  # noqa: F401

from core.docs.catalog import rebuild_index
from core.index import access
from core.insight.analytics import health_report, stale_documents, tag_analytics
from core.insight.brief import session_brief
from core.insight.intelligence import context_for_work_item, suggest_next_action
from core.insight.outline import outline_work_item
from core.insight.similar import similar_documents
from core.insight.tag_suggest import suggest_tags


class Insight(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rebuild_index()
        access.use_engine(None)

    def test_brief_lists_active_work_with_task_counts(self):
        res = session_brief()
        self.assertTrue(res["active_work"])
        item = res["active_work"][0]
        self.assertEqual(item["tasks_total"], item["tasks_completed"] + item["tasks_remaining"])

    def test_brief_filters_by_project(self):
        res = session_brief(project="CYBER Range")
        self.assertEqual(res["project_filter"], "CYBER Range")
        self.assertTrue(all(i["project"] == "CYBER Range" for i in res["active_work"]))

    def test_next_action_flags_a_stalled_item(self):
        res = suggest_next_action()
        self.assertEqual(res["total"], len(res["suggestions"]))
        self.assertEqual(res["suggestions"][0]["action"], "review_blocked")

    def test_context_for_work_item_carries_content(self):
        res = context_for_work_item("access-control-story-1")
        self.assertEqual(res["work_item"]["status"], "In Progress")
        self.assertIn("Access Control story 1", res["work_item"]["content"])

    def test_outline_suggests_tags_project_and_tasks(self):
        res = outline_work_item("Add a search box to the Range Console that filters labs by tag")
        self.assertIn("search", res["suggested_tags"])
        self.assertEqual(res["suggested_project"], "CYBER Range")
        self.assertTrue(res["suggested_tasks"])

    def test_similar_falls_back_to_text_overlap_without_the_service(self):
        res = similar_documents("File uploads", "Upload files through the portal")
        self.assertTrue(any("file-uploads" in s["path"] for s in res["similar"]))
        self.assertIn(res["recommendation"], ("proceed", "review_existing", "likely_duplicate"))

    def test_analytics_shapes(self):
        self.assertIn("current", health_report())
        self.assertTrue(tag_analytics())
        self.assertIsNotNone(stale_documents(days=20))

    def test_suggest_tags(self):
        self.assertIn("suggestions", suggest_tags("Django REST endpoint with permissions"))


if __name__ == "__main__":
    unittest.main()
