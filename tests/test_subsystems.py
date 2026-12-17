"""One focused check per subsystem package: docs, crud, validate, workitems, insight, search, render."""
import unittest

from tests.support import bootstrap

import config
from core.crud.create import create_document
from core.crud.helpers import generate_slug, validate_tags
from core.crud.update import move_work_item, update_document
from core.docs.catalog import rebuild_index
from core.docs.dates import days_since, parse_date
from core.docs.parsing import extract_dates, get_title
from core.insight.analytics import health_report, tag_analytics
from core.insight.tag_suggest import suggest_tags
from core.render.tables import render_markdown
from core.search.search import get_work_items, search_hyperspace
from core.validate.validation import validate_all, validate_single
from core.workitems.task_parse import extract_task_refs, extract_tasks

STORY = dict(type="work-item", title="Subsystem story", tags=["portal", "search"],
             project="Curriculum Management", feature="Search",
             overview="Delivers the Search feature for the subsystem checks.",
             tasks=["Update api/views.py"])


class Docs(unittest.TestCase):
    def test_title_and_dates(self):
        text = "# My Title\n\n- Created: 2026-12-01T09:30\n- Updated: 2026-12-02T10:00\n"
        self.assertEqual(get_title(text, "fallback"), "My Title")
        dates = extract_dates(text)
        self.assertEqual(dates["created"], "2026-12-01T09:30")

    def test_date_helpers_use_frozen_clock(self):
        self.assertEqual(parse_date("2026-12-01T09:30").day, 1)
        self.assertEqual(days_since("2026-12-10T12:00"), 7)

    def test_catalog_lists_documents(self):
        rebuild_index()
        self.assertTrue(search_hyperspace(limit=100))


class Crud(unittest.TestCase):
    def test_slug_and_tags(self):
        self.assertEqual(generate_slug("Hello, World! 2"), "hello-world-2")
        ok, bad = validate_tags(["portal", "definitely-not-a-tag"])
        self.assertEqual(ok, ["portal"])
        self.assertEqual(len(bad), 1)

    def test_create_story_is_complete_and_valid_for_required_sections(self):
        res = create_document(**STORY)
        self.assertTrue(res["success"], res)
        text = (config.WORKSPACE_ROOT / res["path"]).read_text(encoding="utf-8")
        for title in ("Overview", "Acceptance Criteria", "Tasks", "Implementation Notes"):
            self.assertIn(f"## {title}", text)
        missing = [w for w in res.get("warnings", []) if w["rule"] == "structure-missing-section"]
        self.assertEqual(missing, [])
        self.assertEqual(res["id"][:3], "WI-")

    def test_create_requires_feature(self):
        res = create_document(**{**STORY, "feature": ""})
        self.assertIn("error", res)

    def test_update_and_move(self):
        res = create_document(**{**STORY, "title": "Subsystem mover"})
        path = res["path"]
        self.assertTrue(update_document(path, status="In Progress")["success"])
        self.assertIn("error", update_document(path, status="Planned"))
        self.assertIn("move_work_item", update_document(path, status="Complete")["error"])
        moved = move_work_item(res["slug"])
        self.assertNotIn("error", moved, moved)
        self.assertTrue((config.WORKSPACE_ROOT / "work" / "done" / f"{res['slug']}.md").exists())


class Validate(unittest.TestCase):
    def test_bad_document_is_reported(self):
        res = validate_single("ideas/bad-no-sections.md")
        self.assertFalse(res["valid"])

    def test_validate_all_shape(self):
        res = validate_all()
        self.assertGreater(res["total_documents"], 10)
        self.assertIn("violations_by_file", res)


class WorkItems(unittest.TestCase):
    def test_task_refs(self):
        refs = extract_task_refs("Update `api/views.py` and remove helpers.py")
        self.assertIn("api/views.py", refs["paths"])
        self.assertTrue(refs["assessable"])

    def test_extract_tasks(self):
        tasks = extract_tasks("# T\n\n## Tasks\n\n- [x] Done api/a.py\n- [ ] Open api/b.py\n")
        self.assertEqual([t["checked"] for t in tasks], [True, False])
        self.assertEqual(tasks[0]["line"], 5)


class Insight(unittest.TestCase):
    def test_health_and_analytics(self):
        self.assertIn("current", health_report())
        self.assertTrue(tag_analytics())

    def test_suggest_tags(self):
        res = suggest_tags("Django REST endpoint with permissions")
        self.assertIn("suggestions", res)


class Search(unittest.TestCase):
    def test_work_items_filter(self):
        items = get_work_items(status="Complete")
        self.assertTrue(items)


class Render(unittest.TestCase):
    def test_markdown_renders_table_and_task_list(self):
        html, _ = render_markdown("# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n- [ ] item\n")
        self.assertIn("<table", html)
        self.assertIn("item", html)


if __name__ == "__main__":
    unittest.main()
