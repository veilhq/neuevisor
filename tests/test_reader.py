"""Reader pipeline: header stripped, sections and outline, safe body, cache by content hash."""
import unittest

from tests.support import bootstrap

import config
from core.docs import catalog
from core.render import reader
from core.render.cache import RenderCache

ITEM_ID = "WI" + "-901"
DOC = """# Probe doc

Probe description.

- Created: 2026-11-08T14:50
- Updated: 2026-11-13T15:56
- Tags: probe, alpha
- ID: {ITEM_ID}
- Kind: Story
- Status: Planned
- Project: CYBER Range
- Horizon: Sprint

---
## Overview

Text with <script>alert(1)</script> and <b onclick="x()">bold</b> and [other](../ideas/idea-5-range-provisioning.md).

### Detail

- [x] done one
- [ ] open one

## Diagram

```mermaid
graph TD; A-->B;
```
""".replace("{ITEM_ID}", ITEM_ID)


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rel = "work/to-do/probe-doc.md"
        (config.WORKSPACE_ROOT / "work" / "to-do").mkdir(parents=True, exist_ok=True)
        (config.WORKSPACE_ROOT / cls.rel).write_text(DOC, encoding="utf-8")
        catalog.rebuild_index()

    def test_body_has_sections_outline_and_no_header(self):
        body = reader.render_body(self.rel, DOC, "Probe description.")
        html = body["html"]
        self.assertNotIn("doc-title-row", html)
        self.assertNotIn("doc-header-strip", html)
        self.assertNotIn("Probe description.", html)
        self.assertTrue(html.startswith('<section data-h="0" id="doc-overview"><h2>Overview</h2>'))
        self.assertEqual([(o["level"], o["title"]) for o in body["outline"]],
                         [(2, "Overview"), (3, "Detail"), (2, "Diagram")])

    def test_body_drops_the_head_of_untagged_non_work_docs(self):
        doc = "# Plain note\n\nPlain description.\n\n- Created: 2026-12-16T10:00\n- Type: Analysis\n\n---\n## Findings\n\nBody.\n"
        html = reader.render_body("analysis/plain-note.md", doc)["html"]
        self.assertNotIn("<h1", html)
        self.assertNotIn("Plain description.", html)
        self.assertNotIn("Created", html)
        self.assertTrue(html.startswith('<section data-h="0" id="doc-findings">'))

    def test_body_is_sanitized_and_links_become_doc_targets(self):
        html = reader.render_body(self.rel, DOC)["html"]
        self.assertNotIn("<script", html)
        self.assertNotIn("onclick", html)
        self.assertIn('data-doc="work/ideas/idea-5-range-provisioning.md"', html)
        self.assertIn('<pre class="mermaid">', html)
        self.assertIn("task-done", html)

    def test_cache_returns_the_same_object_until_content_changes(self):
        cache = RenderCache(max_entries=2)
        calls = []
        first = cache.get_or_render("a.md", "one", lambda: calls.append(1) or {"n": 1})
        again = cache.get_or_render("a.md", "one", lambda: calls.append(2) or {"n": 2})
        self.assertIs(first, again)
        self.assertEqual(calls, [1])
        cache.get_or_render("a.md", "two", lambda: calls.append(3) or {"n": 3})
        cache.get_or_render("b.md", "x", lambda: {})
        cache.get_or_render("a.md", "one", lambda: calls.append(4) or {"n": 4})
        self.assertEqual(calls, [1, 3, 4])
        self.assertEqual((cache.hits, cache.misses), (1, 4))

    def test_open_document_composes_readout(self):
        doc = reader.open_document(self.rel)
        self.assertEqual(doc["entry"]["title"], "Probe doc")
        self.assertEqual(doc["entry"]["status"], "Planned")
        self.assertEqual(doc["fields"]["kind"], "Story")
        self.assertEqual(doc["fields"]["horizon"], "Sprint")
        self.assertIn("count", doc["drift"])
        self.assertIn(doc["freshness"]["state"], ("missing", "behind", "current"))
        self.assertIn("backlinks", doc)

    def test_missing_document_is_an_error_entry(self):
        self.assertEqual(reader.open_document("work/to-do/none.md")["error"], "not found")

    def test_listing_carries_browse_metadata(self):
        listing = reader.list_documents()
        self.assertTrue(any(d["path"] == self.rel for d in listing))
        keys = {"path", "title", "type", "status", "project", "tags", "updated", "directory"}
        self.assertTrue(keys <= set(listing[0]))


if __name__ == "__main__":
    unittest.main()
