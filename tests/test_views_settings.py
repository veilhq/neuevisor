"""Preferences-driven visibility: roadmap and range only when configured, logs always."""
import unittest

from tests.support import bootstrap, views_fixture as fx

import config
from views import settings


class Settings(unittest.TestCase):
    def tearDown(self):
        fx.set_views(None)

    def test_nothing_configured_hides_roadmap_and_range(self):
        fx.set_views(None)
        self.assertEqual(settings.available(), {"roadmap": False, "range": [], "logs": True})

    def test_unreadable_or_odd_preferences_hide_views(self):
        config.PREFERENCES_FILE.write_text("{not json", encoding="utf-8")
        self.assertEqual(settings.available(), {"roadmap": False, "range": [], "logs": True})
        config.PREFERENCES_FILE.write_text('{"views": 7}', encoding="utf-8")
        self.assertFalse(settings.available()["roadmap"])
        config.PREFERENCES_FILE.write_text("[1]", encoding="utf-8")
        self.assertFalse(settings.available()["roadmap"])

    def test_configured_views_show(self):
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK, "range": fx.RANGE_BLOCK})
        self.assertEqual(settings.available(), {"roadmap": True, "range": ["dev", "qa"], "logs": True})

    def test_roadmap_needs_a_doc_path(self):
        fx.set_views({"roadmap": {"story_plan_doc": "x.md"}})
        self.assertIsNone(settings.roadmap())

    def test_range_keeps_only_http_urls_and_trims_slashes(self):
        fx.set_views({"range": {"environments": {"a": "https://a.test/", "b": "ftp://b.test", "c": 5, "": "https://x"}}})
        self.assertEqual(settings.range_environments(), {"a": "https://a.test"})

    def test_workspace_file_rejects_escapes(self):
        self.assertIsNone(settings.workspace_file("../outside.md"))
        self.assertIsNone(settings.workspace_file(""))
        self.assertIsNone(settings.workspace_file(None))
        self.assertIsNotNone(settings.workspace_file("fixture/roadmap.md"))

    def test_prd_sources_get_default_prefix_and_skip_bad_entries(self):
        fx.set_views({"roadmap": {"roadmap_doc": "r.md", "prd_sources": [{"path": "a.md"}, {"prefix": "X"}, "str"]}})
        self.assertEqual(settings.roadmap()["prd_sources"], [{"path": "a.md", "prefix": "PRD"}])


if __name__ == "__main__":
    unittest.main()
