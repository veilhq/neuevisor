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

    def test_watcher_pushes_a_palette_when_the_legacy_file_changes(self):
        prefs = bootstrap.TMP / "watch-prefs.json"
        prefs.write_text(json.dumps({"hypervisor-accent": "#d2ebfe"}), encoding="utf-8")
        pushed = []

        class Window:
            def evaluate_js(self, script):
                pushed.append(script)

        with mock.patch.object(runtime, "POLL_SECONDS", 0.05):
            runtime.start_theme_watcher(Window(), bootstrap.TMP / "watch-theme-missing.json", prefs)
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


class LiveBatch(unittest.TestCase):
    def test_a_burst_flushes_once_with_unique_paths(self):
        from core.docs.live import ChangeBatcher
        got = []
        batch = ChangeBatcher(got.append, hold=0.1, max_hold=1.0)
        for p in ("a.md", "b.md", "a.md"):
            batch.add(p)
        time.sleep(0.4)
        self.assertEqual(got, [["a.md", "b.md"]])

    def test_steady_changes_flush_by_the_max_hold(self):
        from core.docs.live import ChangeBatcher
        got = []
        batch = ChangeBatcher(got.append, hold=0.2, max_hold=0.3)
        for i in range(8):
            batch.add("d%d.md" % i)
            time.sleep(0.08)
        time.sleep(0.4)
        self.assertGreaterEqual(len(got), 2)
        self.assertEqual(sum(len(g) for g in got), 8)

    def test_live_updates_send_one_call_per_batch(self):
        from core.docs import live
        window = mock.Mock()
        with mock.patch.object(live, "_listeners", []), \
                mock.patch.object(live.ChangeBatcher.__init__, "__defaults__", (0.05, 1.0)):
            runtime.start_live_updates(window)
            live.emit_change("work/x.md")
            live.emit_change("work/y.md")
            time.sleep(0.3)
        window.evaluate_js.assert_called_once_with('window.liveUpdate&&liveUpdate(["work/x.md", "work/y.md"])')


if __name__ == "__main__":
    unittest.main()
