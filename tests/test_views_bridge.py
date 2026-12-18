"""The view bridge methods are thin and never return the range token."""
import json
import unittest

from tests.support import bootstrap, views_fixture as fx

from bridge.api import NeuevisorAPI

TOKEN = "bridge-token-value"


class ViewBridge(unittest.TestCase):
    def setUp(self):
        self.api = NeuevisorAPI()
        fx.write_docs()
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK, "range": fx.RANGE_BLOCK})
        self.addCleanup(fx.set_views, None)
        self.addCleanup(self.api.range_disconnect)

    def test_views_available_follows_preferences(self):
        self.assertEqual(self.api.views_available(), {"roadmap": True, "range": ["dev", "qa"], "logs": True})
        fx.set_views(None)
        self.assertEqual(self.api.views_available(), {"roadmap": False, "range": [], "logs": True})

    def test_roadmap_data_is_json(self):
        data = self.api.roadmap_data()
        self.assertTrue(data["ok"])
        json.dumps(data)

    def test_roadmap_progress_without_network_when_ado_unset(self):
        fx.set_views({"roadmap": dict(fx.ROADMAP_BLOCK, ado={})})
        self.assertEqual(self.api.roadmap_progress()["reason"], "no_ado_config")

    def test_range_flow_never_returns_the_token(self):
        self.assertEqual(self.api.range_refresh()["reason"], "no_token")
        self.assertTrue(self.api.range_connect(TOKEN, "dev")["ok"])
        self.assertNotIn(TOKEN, json.dumps(self.api.range_status()))
        self.assertTrue(self.api.range_disconnect()["ok"])
        self.assertFalse(self.api.range_status()["connected"])

    def test_logs_methods_check_arguments(self):
        self.assertTrue(self.api.logs_list()["ok"])
        for source, name in (("workspace", "../x.log"), ("nope", "a.log"), ("workspace", "a.txt"), (None, None)):
            self.assertEqual(self.api.logs_tail(source, name)["reason"], "not_found")


if __name__ == "__main__":
    unittest.main()
