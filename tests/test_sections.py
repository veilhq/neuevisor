"""Copying one H2 section: fence-aware splitting, title matching, and the bridge call."""
import unittest
from unittest import mock

from tests.support import bootstrap  # noqa: F401  (points config at temp folders)

import config
from bridge.api import NeuevisorAPI
from core.docs import sections
from core.ui import clipboard

DOC = """# Title

One line.

- Created: 2026-01-01T00:00
- Updated: 2026-01-01T00:00

---

## Overview

First section.

---

## PR Notes

3 files changed.

- Main item
  - nested

```
## not a heading
```

~~~
```
## still not a heading
~~~

## `Code` and [Link](x.md) **Bold** ##

Styled.

## Empty

## Overview

Second overview.
"""


class Split(unittest.TestCase):
    def test_sections_in_order_ignoring_fenced_headings(self):
        titles = [title for title, _ in sections.split_sections(DOC)]
        self.assertEqual(titles, ["Overview", "PR Notes", "`Code` and [Link](x.md) **Bold**", "Empty", "Overview"])

    def test_body_keeps_markdown_and_drops_heading_and_trailing_rule(self):
        self.assertEqual(sections.section_text(DOC, "Overview"), "First section.")
        notes = sections.section_text(DOC, "PR Notes")
        self.assertTrue(notes.startswith("3 files changed.\n\n- Main item\n  - nested"))
        self.assertIn("## not a heading", notes)
        self.assertIn("## still not a heading", notes)
        self.assertNotIn("## PR Notes", notes)

    def test_title_matches_the_rendered_text(self):
        self.assertEqual(sections.section_text(DOC, "  code AND link bold "), "Styled.")
        self.assertEqual(sections.section_text(DOC, "pr notes").split("\n")[0], "3 files changed.")

    def test_repeated_titles_pick_by_occurrence(self):
        self.assertEqual(sections.section_text(DOC, "Overview", 1), "Second overview.")
        for bad in (2, -1, "1", None):
            self.assertIsNone(sections.section_text(DOC, "Overview", bad), repr(bad))

    def test_missing_and_empty_sections(self):
        self.assertIsNone(sections.section_text(DOC, "Absent"))
        self.assertEqual(sections.section_text(DOC, "Empty"), "")
        self.assertEqual(sections.split_sections("no headings\n"), [])


class Bridge(unittest.TestCase):
    REL = "work/to-do/copy-section-fixture.md"

    def setUp(self):
        self.api = NeuevisorAPI()
        self.full = config.WORKSPACE_ROOT / self.REL
        self.full.parent.mkdir(parents=True, exist_ok=True)
        self.full.write_text(DOC, encoding="utf-8")

    def tearDown(self):
        self.full.unlink(missing_ok=True)

    def test_copies_the_section_markdown(self):
        copied = []
        with mock.patch.object(clipboard, "copy_text", lambda text: copied.append(text) or True):
            result = self.api.copy_section(self.REL, "Overview", 1)
        self.assertEqual(result, {"ok": True, "chars": len("Second overview.")})
        self.assertEqual(copied, ["Second overview."])

    def test_errors_never_touch_the_clipboard(self):
        with mock.patch.object(clipboard, "copy_text") as copy:
            self.assertEqual(self.api.copy_section(self.REL, "Absent")["error"], "section not found")
            self.assertEqual(self.api.copy_section("work/to-do/absent.md", "Overview")["error"], "not found")
            for bad in ("", "   ", None, 5):
                self.assertIn("error", self.api.copy_section(self.REL, bad), repr(bad))
            copy.assert_not_called()

    def test_empty_section_reports_zero_chars(self):
        with mock.patch.object(clipboard, "copy_text", return_value=False):
            self.assertEqual(self.api.copy_section(self.REL, "Empty"), {"ok": False, "chars": 0})


if __name__ == "__main__":
    unittest.main()
