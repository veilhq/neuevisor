"""Command bar core: reference parser, jumps, hybrid search, directories, launcher, reindex job, export."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support import bootstrap

import config
from core.apps import launcher
from core.docs import catalog, directory
from core.reference import parse, sheets
from core.search import hybrid, jump
from core.service import client, reindex_job
from core.ui import clipboard, export

SHEET = """# Status Codes

Quick lookup.

## HTTP

| Code | Meaning | Retry |
|------|---------|-------|
| `404` | Not found | No |
| `503` | Service unavailable | Yes - after a delay |

## Shell

```bash
# list files
ls -la   # long listing
git status
```

## Symbols

| Char | Name | Alt code |
|------|------|----------|
| \u00e9 | e acute | 0233 |
"""

NOTE = """# Zebra Handbook

Field notes.

## Overview

Plain overview text.

## Migration Steps

Run the quokka migration before the release.
"""


def add_doc(rel: str, text: str) -> None:
    path = config.WORKSPACE_ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    catalog.refresh_single(rel)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog.rebuild_index()
        add_doc("reference/status-codes.md", SHEET)
        add_doc("research/zebra-handbook.md", NOTE)


class ReferenceParser(Base):
    def test_sections_and_entries(self):
        sections = dict(parse.parse_sheet(SHEET))
        self.assertEqual(list(sections), ["HTTP", "Shell", "Symbols"])
        first = sections["HTTP"][0]
        self.assertEqual((first["value"], first["desc"]), ("404", "Not found"))
        self.assertIn("Retry: Yes - after a delay", sections["HTTP"][1]["meta"])

    def test_shell_commands_take_the_comment(self):
        cmds = dict(parse.parse_sheet(SHEET))["Shell"]
        self.assertEqual([c["value"] for c in cmds], ["ls -la", "git status"])
        self.assertEqual((cmds[0]["desc"], cmds[1]["desc"]), ("long listing", "list files"))
        self.assertTrue(all(c["command"] for c in cmds))

    def test_alt_codes_copy_digits(self):
        entry = dict(parse.parse_sheet(SHEET))["Symbols"][0]
        self.assertEqual(entry["glyph"], "\u00e9")
        self.assertEqual(entry["codes"][0][1], "0233")

    def test_find_matches_every_word_and_ranks_exact_value_first(self):
        hit = sheets.find("404")[0]
        self.assertEqual((hit["copy"], hit["section"], hit["sheet"]), ("404", "HTTP", "Status Codes"))
        self.assertEqual(sheets.find("not found")[0]["copy"], "404")
        self.assertEqual(sheets.find("zzzz"), [])
        self.assertEqual(sheets.find(""), [])

    def test_templates_and_underscore_sheets_are_skipped(self):
        add_doc("reference/_draft.md", "# Draft\n\n## A\n\n| Code |\n|---|\n| `777` |\n")
        self.assertEqual(sheets.find("777"), [])


class Jumps(Base):
    def test_work_id_forms(self):
        wid = "WI" + "-12"
        self.assertEqual(jump.parse_work_id(wid.lower()), (wid, True))
        self.assertEqual(jump.parse_work_id("WI12"), (wid, True))
        self.assertEqual(jump.parse_work_id("012"), (wid, False))
        self.assertIsNone(jump.parse_work_id("zebra"))

    def test_work_id_resolves_to_its_document(self):
        entry = next(e for e in catalog.all_entries() if e.get("work_id"))
        for query in (entry["work_id"], entry["work_id"].lower(), entry["work_id"].split("-")[1]):
            self.assertEqual(jump.resolve(query)[0], {"path": entry["path"], "via": "id"})

    def test_file_names_resolve(self):
        for query in ("zebra-handbook", "zebra-handbook.md", "research/zebra-handbook", "Zebra Handbook"):
            self.assertEqual(jump.resolve(query)[0], {"path": "research/zebra-handbook.md", "via": "file"}, query)

    def test_no_match_and_short_input(self):
        self.assertEqual(jump.resolve("zz"), [])
        self.assertEqual(jump.resolve("no-such-file-anywhere"), [])
        self.assertEqual(jump.resolve("x" * 400), [])
        self.assertEqual(jump.resolve(None), [])


class OfflineService(unittest.TestCase):
    def test_closed_port_fails_fast(self):
        import time
        start = time.perf_counter()
        with self.assertRaises(OSError):
            client.keyword("anything", port=1, timeout=4.0)
        self.assertLess(time.perf_counter() - start, 0.5)


class Hybrid(Base):
    def test_catalog_hit_opens_at_the_matched_section(self):
        hit = hybrid.catalog_hits("quokka")[0]
        self.assertEqual((hit["path"], hit["section"]), ("research/zebra-handbook.md", "Migration Steps"))
        self.assertIn("quokka", hit["snippet"])

    def test_local_results_groups(self):
        out = hybrid.local_results("404")
        self.assertEqual(out["reference"][0]["copy"], "404")
        self.assertEqual(set(out), {"jump", "docs", "reference"})
        self.assertEqual(hybrid.local_results("   "), {"jump": [], "docs": [], "reference": []})
        self.assertEqual(hybrid.local_results(5)["docs"], [])

    def test_offline_service(self):
        with mock.patch.object(client, "_call", side_effect=OSError("down")):
            self.assertEqual(hybrid.keyword_hits("quokka"), {"mode": "offline", "hits": []})
            self.assertEqual(hybrid.semantic_hits("quokka")["mode"], "offline")
        self.assertEqual(hybrid.keyword_hits("")["hits"], [])

    def test_semantic_group_only_in_semantic_mode(self):
        raw = {"hits": [{"path": "research/zebra-handbook.md", "section": "Migration Steps", "content": "the quokka migration"},
                        {"path": "research/zebra-handbook.md", "section": "Overview", "content": "dupe"},
                        {"path": "gone/missing.md", "section": "", "content": "x"}]}
        with mock.patch.object(client, "_call", return_value={**raw, "mode": "semantic", "state": "ready"}):
            out = hybrid.semantic_hits("quokka")
        self.assertEqual((out["mode"], len(out["hits"])), ("semantic", 1))
        self.assertEqual(out["hits"][0]["section"], "Migration Steps")
        with mock.patch.object(client, "_call", return_value={**raw, "mode": "keyword", "state": "loading"}):
            out = hybrid.semantic_hits("quokka")
        self.assertEqual((out["hits"], out["state"]), ([], "loading"))


class Directories(Base):
    def test_root_and_folder(self):
        root = directory.list_directory("")
        self.assertEqual(root["more"], 0)
        names = {f["name"] for f in root["folders"]}
        self.assertTrue({"work", "reference", "research"} <= names)
        work = directory.list_directory("work")
        self.assertEqual([c["path"] for c in work["crumbs"]], ["", "work"])
        self.assertEqual(work["count"], sum(f["count"] for f in work["folders"]) + work["direct"])
        self.assertTrue(work["description"].startswith("Actionable work items"))
        self.assertEqual(directory.list_directory("work/to-do")["description"], "")

    def test_more_line_counts_files_past_the_newest_six(self):
        for n in range(9):
            add_doc(f"patterns/extra-{n}.md", f"# Extra {n}\n\nbody\n")
        page = directory.list_directory("patterns")
        self.assertEqual(len(page["files"]), directory.NEWEST_LIMIT)
        self.assertEqual(page["more"], page["direct"] - directory.NEWEST_LIMIT)
        self.assertGreater(page["more"], 0)

    def test_bad_paths(self):
        for bad in ("../x", "work/../..", 5, "a" * 400, "nope/none"):
            self.assertIn("error", directory.list_directory(bad))
        self.assertEqual(directory.list_directory("\\work")["path"], "work")


class Launcher(Base):
    def test_apps_have_marks_and_neuevisor_leads(self):
        real = config.APP_DIR.parent
        marks = {k: real / v.relative_to(config.WORKSPACE_ROOT) for k, v in config.APP_MARKS.items() if k != "neuevisor"}
        marks["neuevisor"] = config.APP_MARKS["neuevisor"]
        with mock.patch.dict(config.APP_MARKS, marks), mock.patch.dict(launcher._marks, clear=True):
            apps = launcher.list_apps()
        self.assertEqual((apps[0]["id"], apps[0]["active"]), ("neuevisor", True))
        self.assertEqual([a["id"] for a in apps].count("neuevisor"), 1)
        self.assertNotIn("hypervisor", [a["id"] for a in apps])
        self.assertEqual(apps[-1]["id"], "launchdev")
        self.assertTrue(all(a["inner"] and a["viewBox"] for a in apps))
        json.dumps(apps)

    def test_missing_mark_drops_the_tile(self):
        with mock.patch.dict(launcher._marks, clear=True):
            self.assertEqual([a["id"] for a in launcher.list_apps()], ["neuevisor"])

    def test_launch_goes_through_the_backend_for_registry_ids_only(self):
        backend = mock.Mock(return_value={"ok": True, "focused": True})
        with mock.patch.object(launcher, "_launch_backend", return_value=backend):
            self.assertEqual(launcher.launch("hypereye"), {"ok": True, "focused": True, "error": ""})
            backend.assert_called_once_with("hypereye")
            for bad in ("nope", "neuevisor", "hypervisor", None, 4, "../x"):
                self.assertFalse(launcher.launch(bad)["ok"])
            self.assertEqual(backend.call_count, 1)

    def test_launchdev_opens_the_script_in_a_console(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "launch.cmd"
            with mock.patch.object(config, "LAUNCH_DEV_SCRIPT", script), \
                    mock.patch.object(launcher, "_open_console") as opener:
                self.assertFalse(launcher.launch("launchdev")["ok"])
                opener.assert_not_called()
                script.write_text("@echo off\n", encoding="utf-8")
                self.assertEqual(launcher.launch("launchdev"), {"ok": True, "focused": False, "error": ""})
                opener.assert_called_once_with(script)
                opener.side_effect = OSError("boom")
                self.assertEqual(launcher.launch("launchdev")["error"], "boom")

    def test_backend_failure_is_reported(self):
        with mock.patch.object(launcher, "_launch_backend", return_value=mock.Mock(side_effect=OSError("boom"))):
            self.assertEqual(launcher.launch("hypereye")["error"], "boom")


class ReindexJob(Base):
    def test_offline_does_not_start(self):
        with mock.patch.object(client, "health", side_effect=OSError):
            self.assertEqual(reindex_job.start(), {"started": False, "reason": "offline"})

    def test_run_records_the_result(self):
        with mock.patch.object(client, "health", return_value={}), \
                mock.patch.object(client, "reindex", return_value={"indexed": 3, "chunks": 9, "extra": 1}):
            self.assertTrue(reindex_job.start()["started"])
            for _ in range(100):
                if not reindex_job.status()["running"]:
                    break
                import time
                time.sleep(0.02)
        self.assertEqual(reindex_job.status(), {"running": False, "result": {"indexed": 3, "chunks": 9}, "error": ""})

    def test_second_start_while_running_is_refused(self):
        with mock.patch.dict(reindex_job._state, {"running": True}):
            self.assertEqual(reindex_job.start(), {"started": False, "reason": "running"})


class Export(unittest.TestCase):
    def test_page_is_inert(self):
        body = '<h1 onclick="x()">T</h1><script>alert(1)</script><a href="javascript:alert(1)">a</a><p>ok</p>'
        page = export.build_export("T <x>", "p{color:red}</style>", '--a:"1"', body)
        for bad in ("<script", "onclick", "javascript:"):
            self.assertNotIn(bad, page)
        self.assertIn("<p>ok</p>", page)
        self.assertIn("default-src 'none'", page)
        self.assertEqual(page.count("</style>"), 1)

    def test_escaped_code_samples_keep_their_text(self):
        shown = "&lt;img onerror=&quot;x()&quot;&gt;"
        self.assertIn(shown, export.build_export("T", "", "", "<pre>" + shown + "</pre>"))
        self.assertNotIn("onclick", export.clean_body('<p title="a>b" onclick="x()">t</p>'))

    def test_odd_forms_are_dropped(self):
        for body in ("<svg/onload=alert(1)>", '<a href="&#106;avascript:alert(1)">x</a>', "<p>a</p><script>alert(1)"):
            out = export.clean_body(body)
            for bad in ("onload", "javascript", "&#106", "<script", "alert"):
                self.assertNotIn(bad, out, body)
        self.assertIn('href="/docs/javascript-guide"', export.clean_body('<a href="/docs/javascript-guide">x</a>'))

    def test_save_names_the_file_and_honors_cancel(self):
        self.assertEqual(export.suggest_name("My Doc: v2!"), "My-Doc-v2.html")
        self.assertEqual(export.suggest_name(None), "document.html")
        self.assertEqual(export.save("T", "", "", "<p>x</p>", lambda name: ""), {"ok": False, "cancelled": True})

    def test_write_checks_the_name_and_size(self):
        target = bootstrap.TMP / "out.html"
        self.assertEqual(export.write_export(str(target), "<p>x</p>"), {"ok": True, "path": str(target)})
        self.assertEqual(target.read_text(encoding="utf-8"), "<p>x</p>")
        self.assertFalse(export.write_export(str(bootstrap.TMP / "out.txt"), "x")["ok"])
        self.assertFalse(export.write_export(5, "x")["ok"])
        with mock.patch.object(export, "MAX_BYTES", 3):
            self.assertEqual(export.write_export(str(target), "abcd")["error"], "too large")


class Clipboard(unittest.TestCase):
    def test_rejects_bad_input_without_touching_the_clipboard(self):
        with mock.patch.object(clipboard, "_win32_copy") as copy:
            for bad in (None, 3, "", "x" * (clipboard.MAX_CHARS + 1)):
                self.assertFalse(clipboard.copy_text(bad))
            copy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
