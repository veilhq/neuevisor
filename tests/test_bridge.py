"""Bridge contract: the exact public surface, path checks, and result shapes."""
import json
import unittest
from unittest import mock

from tests.support import bootstrap

import config
from bridge.api import NeuevisorAPI
from core.docs import catalog

SURFACE = {"get_accent", "get_ui_state", "list_docs", "mermaid_source", "open_doc", "open_external",
           "reindex_status", "set_ui_state"}
ESCAPES = ["../secret.md", "..\\secret.md", "work/../../secret.md", "/etc/passwd.md", "C:/Windows/x.md",
           "c:\\x.md", "work/to-do/x.txt", "", None, 7, "a\x00.md", "work/" + "a" * 500 + ".md"]


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = NeuevisorAPI()
        catalog.rebuild_index()

    def test_public_surface_is_exactly_the_contract(self):
        public = {n for n in dir(self.api) if not n.startswith("_") and callable(getattr(self.api, n))}
        self.assertEqual(public, SURFACE)
        self.assertEqual(set(vars(self.api)), set())

    def test_list_docs_shape(self):
        docs = self.api.list_docs()
        self.assertGreater(len(docs), 10)
        self.assertTrue({"path", "title", "type", "status", "project", "tags", "updated", "directory"} <= set(docs[0]))
        json.dumps(docs)

    def test_open_doc_shape(self):
        path = next(d["path"] for d in self.api.list_docs() if d["type"] == "work-item")
        with mock.patch("core.service.client._call", side_effect=OSError("down")):
            doc = self.api.open_doc(path)
        self.assertEqual(doc["path"], path)
        for key in ("entry", "fields", "html", "outline", "backlinks", "drift", "freshness", "related"):
            self.assertIn(key, doc)
        self.assertEqual(doc["related"], {"mode": "offline", "items": []})
        json.dumps(doc)

    def test_open_doc_rejects_paths_outside_the_workspace(self):
        outside = config.WORKSPACE_ROOT.parent / "secret.md"
        outside.write_text("# secret\n", encoding="utf-8")
        for bad in ESCAPES:
            result = self.api.open_doc(bad)
            self.assertIn("error", result, repr(bad))
            self.assertNotIn("html", result, repr(bad))

    def test_open_doc_missing_file(self):
        self.assertEqual(self.api.open_doc("work/to-do/absent.md")["error"], "not found")

    def test_reindex_status_offline_and_online(self):
        with mock.patch("core.service.client._call", side_effect=OSError("down")):
            self.assertEqual(self.api.reindex_status()["state"], "offline")
        info = {"state": "ready", "semantic": True, "indexing": False, "chunks": 5, "last_reindex": None, "x": 1}
        with mock.patch("core.service.client._call", return_value=info):
            self.assertEqual(self.api.reindex_status(), {k: v for k, v in info.items() if k != "x"})

    def test_open_external_allows_only_web_links(self):
        with mock.patch("webbrowser.open", return_value=True) as opened:
            self.assertTrue(self.api.open_external("https://example.com/a"))
            for bad in ("file:///c:/x", "javascript:alert(1)", "ms-msdt:x", "", None, 5):
                self.assertFalse(self.api.open_external(bad), repr(bad))
            self.assertEqual(opened.call_count, 1)

    def test_ui_state_round_trip_keeps_known_keys_only(self):
        self.assertTrue(self.api.set_ui_state({"zoom": 4, "narrow": True, "doc": "work/x.md", "evil": 1}))
        got = self.api.get_ui_state()
        self.assertEqual({k: got[k] for k in ("zoom", "narrow", "doc")}, {"zoom": 4, "narrow": True, "doc": "work/x.md"})
        self.assertNotIn("evil", got)
        self.api.set_ui_state({"zoom": "big", "narrow": 1})
        self.assertEqual(self.api.get_ui_state()["zoom"], 4)
        self.assertFalse(self.api.set_ui_state("x"))

    def test_seen_keeps_newest_fifty_integer_stamps(self):
        seen = {"d%03d.md" % i: i for i in range(60)}
        seen["bad.md"] = "x"
        self.api.set_ui_state({"seen": seen})
        got = self.api.get_ui_state()["seen"]
        self.assertEqual(len(got), 50)
        self.assertNotIn("bad.md", got)
        self.assertIn("d059.md", got)

    def test_accent_reads_hypervisor_preferences_without_writing_them(self):
        prefs = bootstrap.TMP / "prefs.json"
        prefs.write_text(json.dumps({"hypervisor-accent": "#d2ebfe", "hypervisor-light-mode": "1"}), encoding="utf-8")
        before = prefs.read_bytes()
        with mock.patch.object(config, "HYPERVISOR_PREFERENCES_FILE", prefs):
            palette = self.api.get_accent()
        self.assertEqual(palette["accent"].lower(), "#d2ebfe")
        self.assertTrue(palette["lightMode"])
        self.assertEqual(prefs.read_bytes(), before)
        with mock.patch.object(config, "HYPERVISOR_PREFERENCES_FILE", bootstrap.TMP / "missing.json"):
            self.assertFalse(self.api.get_accent()["lightMode"])

    def test_mermaid_source_is_the_vendored_file(self):
        source = bootstrap.TMP / "m.js"
        source.write_text("var mermaid=1;", encoding="ascii")
        with mock.patch.object(config, "MERMAID_FILE", source):
            self.assertEqual(self.api.mermaid_source(), "var mermaid=1;")


if __name__ == "__main__":
    unittest.main()
