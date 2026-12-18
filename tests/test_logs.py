"""Log list and tail: rotation exclusion, folder containment, offset polling."""
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from tests.support import bootstrap

import config
from views import logs
from views.logs import files


class Logs(unittest.TestCase):
    def setUp(self):
        self.ws = bootstrap.TMP / "ws-logs"
        self.own = bootstrap.TMP / "own-logs"
        for folder in (self.ws, self.own):
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
        patches = [mock.patch.object(config, "WORKSPACE_LOG_DIR", self.ws), mock.patch.object(config, "LOG_DIR", self.own)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def write(self, folder, name, text, mtime=None):
        path = folder / name
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        if mtime:
            os.utime(path, (mtime, mtime))
        return path

    def test_list_excludes_rotation_backups_and_other_files_and_sorts_newest_first(self):
        self.write(self.ws, "old.log", "a\n", 1_000_000)
        self.write(self.ws, "new.log", "bb\n", 2_000_000)
        self.write(self.ws, "new.log.1", "x\n")
        self.write(self.ws, "notes.txt", "x\n")
        (self.ws / "dir.log").mkdir()
        self.write(self.own, "neuevisor.log", "z\n")
        listing = logs.list_logs()["sources"]
        self.assertEqual([f["name"] for f in listing["workspace"]], ["new.log", "old.log"])
        self.assertEqual(listing["workspace"][0]["size"], 3)
        self.assertEqual([f["name"] for f in listing["neuevisor"]], ["neuevisor.log"])
        self.assertEqual(set(listing["workspace"][0]), {"name", "size", "modified"})

    def test_missing_folder_lists_empty(self):
        shutil.rmtree(self.ws)
        self.assertEqual(logs.list_logs()["sources"]["workspace"], [])

    def test_tail_returns_last_lines_of_a_long_file(self):
        self.write(self.ws, "a.log", "".join("line %d\n" % i for i in range(1000)))
        result = logs.tail_log("workspace", "a.log")
        self.assertEqual(len(result["lines"]), files.TAIL_LINES)
        self.assertEqual(result["lines"][-1], "line 999")
        self.assertEqual(result["lines"][0], "line 800")
        self.assertTrue(result["reset"])
        self.assertEqual(result["offset"], result["size"])

    def test_tail_short_file_and_empty_file(self):
        self.write(self.ws, "s.log", "one\ntwo\n")
        self.assertEqual(logs.tail_log("workspace", "s.log")["lines"], ["one", "two"])
        self.write(self.ws, "e.log", "")
        empty = logs.tail_log("workspace", "e.log")
        self.assertEqual((empty["lines"], empty["offset"]), ([], 0))

    def test_poll_returns_only_complete_new_lines(self):
        path = self.write(self.ws, "p.log", "one\ntwo\n")
        first = logs.tail_log("workspace", "p.log")
        with path.open("ab") as handle:
            handle.write(b"three\nfour-partial")
        second = logs.tail_log("workspace", "p.log", first["offset"])
        self.assertEqual((second["lines"], second["reset"]), (["three"], False))
        with path.open("ab") as handle:
            handle.write(b" done\n")
        third = logs.tail_log("workspace", "p.log", second["offset"])
        self.assertEqual(third["lines"], ["four-partial done"])
        self.assertEqual(logs.tail_log("workspace", "p.log", third["offset"])["lines"], [])

    def test_shrunk_file_resets(self):
        path = self.write(self.ws, "r.log", "a\nb\nc\nd\n")
        offset = logs.tail_log("workspace", "r.log")["offset"]
        path.write_text("new\n", encoding="utf-8")
        result = logs.tail_log("workspace", "r.log", offset)
        self.assertTrue(result["reset"])
        self.assertEqual(result["lines"], ["new"])

    def test_bad_offsets_restart_and_bad_bytes_decode(self):
        self.write(self.ws, "b.log", b"ok\n\xff\xfe bad\r\n")
        for offset in (-1, 10_000, "7", 1.5):
            result = logs.tail_log("workspace", "b.log", offset)
            self.assertTrue(result["reset"], offset)
        self.assertEqual(result["lines"][0], "ok")
        self.assertTrue(result["lines"][1].endswith(" bad"))

    def test_long_lines_are_capped(self):
        self.write(self.ws, "l.log", "x" * 5000 + "\n")
        self.assertEqual(len(logs.tail_log("workspace", "l.log")["lines"][0]), files.MAX_LINE_CHARS)

    def test_name_and_source_checks(self):
        self.write(self.ws, "ok.log", "a\n")
        self.write(self.ws, "ok.log.1", "a\n")
        (self.ws.parent / "outside.log").write_text("secret\n", encoding="utf-8")
        bad = ["../outside.log", "..\\outside.log", "sub/ok.log", "ok.log.1", "ok.txt", "", None, 5, "ok.log\x00",
               "C:/Windows/win.ini", "/etc/passwd", str(self.ws / "ok.log"), "nope.log", "."]
        for name in bad:
            self.assertEqual(logs.tail_log("workspace", name), {"ok": False, "reason": "not_found"}, repr(name))
        for source in ("other", None, "", "../ws-logs", 3):
            self.assertEqual(logs.tail_log(source, "ok.log"), {"ok": False, "reason": "not_found"}, repr(source))
        self.assertTrue(logs.tail_log("workspace", "ok.log")["ok"])

    def test_sources_are_separate_folders(self):
        self.write(self.own, "only-own.log", "a\n")
        self.assertFalse(logs.tail_log("workspace", "only-own.log")["ok"])
        self.assertTrue(logs.tail_log("neuevisor", "only-own.log")["ok"])

    def test_symlink_escape_is_rejected(self):
        target = self.ws.parent / "linked-target.log"
        target.write_text("secret\n", encoding="utf-8")
        link = self.ws / "link.log"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        self.assertFalse(logs.tail_log("workspace", "link.log")["ok"])


if __name__ == "__main__":
    unittest.main()
