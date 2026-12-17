"""Window runtime helpers: index service start-up and the shared theme watcher."""
import json
import time
import unittest
from unittest import mock

from tests.support import bootstrap

import config
from bridge import runtime
from core.service import client


class Runtime(unittest.TestCase):
    def test_service_is_started_only_when_nothing_answers(self):
        with mock.patch.object(client, "health", return_value={}), mock.patch.object(runtime.subprocess, "Popen") as popen:
            self.assertFalse(runtime.ensure_index_service())
            popen.assert_not_called()
        with mock.patch.object(client, "health", side_effect=OSError), mock.patch.object(runtime.subprocess, "Popen") as popen:
            self.assertTrue(runtime.ensure_index_service())
            self.assertEqual(popen.call_args.args[0][-2:], ["-m", "core.service"])

    def test_watcher_pushes_a_palette_when_the_file_changes(self):
        prefs = bootstrap.TMP / "watch-prefs.json"
        prefs.write_text(json.dumps({"hypervisor-accent": "#d2ebfe"}), encoding="utf-8")
        pushed = []

        class Window:
            def evaluate_js(self, script):
                pushed.append(script)

        with mock.patch.object(runtime, "POLL_SECONDS", 0.05):
            runtime.start_theme_watcher(Window(), prefs)
            time.sleep(0.2)
            prefs.write_text(json.dumps({"hypervisor-accent": "#ff00aa"}), encoding="utf-8")
            deadline = time.time() + 3
            while not pushed and time.time() < deadline:
                time.sleep(0.05)
        self.assertTrue(pushed and pushed[0].startswith("if(window.applyAccent)window.applyAccent("))


class RelatedTimeout(unittest.TestCase):
    def test_related_uses_a_short_timeout_and_survives_failure(self):
        from core.render import reader
        with mock.patch.object(client, "related", side_effect=TimeoutError) as call:
            self.assertEqual(reader.related_documents("work/x.md")["items"], [])
            self.assertEqual(call.call_args.kwargs["timeout"], reader.RELATED_TIMEOUT)
        self.assertLessEqual(reader.RELATED_TIMEOUT, 3)


if __name__ == "__main__":
    unittest.main()
