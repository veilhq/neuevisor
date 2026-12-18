"""Conventions are read from the template files: loader, derived tables, drift and fill."""
import shutil
import unittest
from pathlib import Path

from tests.support import bootstrap, fixture_tree
from tests.support.allowance import CREATE_ONLY_SECTIONS, DRIFT_SECTIONS
from tests.support.legacy_tables import (EXPECTED_DRIFT, LEGACY_HORIZONS, LEGACY_REQUIRED,
                                         LEGACY_STATUSES, LEGACY_TRANSITIONS)

import config
from core.conventions import rules
from core.conventions.drift import diff_required, diff_values
from core.conventions.fill import PLACEHOLDER, ensure_required_sections
from core.conventions.loader import TemplateError, default_templates, load_template
from core.conventions.registry import load_projects, next_work_id, normalize_work_id, seed_from_legacy

WI = "WI" + "-"


def derived_by_kind() -> dict[str, list[str]]:
    out = dict(rules.KIND_REQUIRED_SECTIONS)
    out["idea"] = rules.REQUIRED_SECTIONS["idea"]
    out["adr"] = rules.REQUIRED_SECTIONS["adr"]
    return out


class LoaderTests(unittest.TestCase):
    def test_story_template_parts(self):
        spec = load_template(config.TEMPLATES_DIR, "work-item-template.md")
        self.assertIn("Planned", spec.options("Status"))
        self.assertIn("Sprint+1", spec.options("Horizon"))
        titles = [s.title for s in spec.sections]
        self.assertIn("Overview", titles)

    def test_missing_template_raises(self):
        with self.assertRaises(TemplateError):
            load_template(config.TEMPLATES_DIR, "no-such-template.md")

    def test_missing_folder_falls_back_to_built_in_templates(self):
        empty = bootstrap.TMP / "no-templates"
        try:
            specs = rules.reload(empty)
            self.assertEqual(len(specs), len(default_templates()))
            self.assertEqual(rules.WORK_ITEM_KINDS, ["story", "spike", "bug"])
            self.assertIn("Planned", rules.VALID_TRANSITIONS)
            self.assertIn("Backlog", rules.VALID_HORIZONS)
        finally:
            rules.reload()

    def test_workspace_file_overrides_built_in(self):
        partial = bootstrap.TMP / "partial-templates"
        partial.mkdir()
        (partial / "idea-template.md").write_text("# Own idea\n\n## Only Section\n\nWrite this.\n", encoding="ascii")
        self.assertEqual(load_template(partial, "idea-template.md").required_sections(), ["only section"])
        self.assertIn("overview", load_template(partial, "work-item-template.md").required_sections())

    def test_built_in_templates_match_the_fixture_templates(self):
        fixture = fixture_tree.load_templates()
        for name, text in default_templates().items():
            self.assertEqual(text, fixture[name].replace("\r\n", "\n"), name)

    def test_optional_marker_in_intro_makes_section_optional(self):
        tmp = bootstrap.TMP / "opt"
        tmp.mkdir()
        (tmp / "t.md").write_text(
            "# Title\n\n## Needed\n\nWrite this.\n\n## Extra\n\nOptional - skip when empty.\n\n"
            "## Later\n\nWrite this too.\n", encoding="ascii")
        spec = load_template(tmp, "t.md")
        self.assertEqual(spec.required_sections(), ["needed", "later"])


class DerivedTableTests(unittest.TestCase):
    def test_statuses_match_legacy(self):
        story = load_template(config.TEMPLATES_DIR, "work-item-template.md")
        self.assertIsNone(diff_values(story.options("Status"), LEGACY_STATUSES))
        self.assertEqual({k: set(v) for k, v in rules.VALID_TRANSITIONS.items()}, LEGACY_TRANSITIONS)

    def test_horizons_and_projects_match_legacy(self):
        self.assertIsNone(diff_values(rules.VALID_HORIZONS, LEGACY_HORIZONS))
        self.assertIsNone(diff_values(rules.TEMPLATE_PROJECTS, load_projects()))

    def test_kinds(self):
        self.assertEqual(rules.WORK_ITEM_KINDS, ["story", "spike", "bug"])

    def test_required_sections_drift_is_the_expected_list(self):
        drift = diff_required(derived_by_kind(), LEGACY_REQUIRED)
        self.assertEqual(drift, EXPECTED_DRIFT)

    def test_parity_allowance_is_exactly_the_computed_drift(self):
        drift = diff_required(derived_by_kind(), LEGACY_REQUIRED)
        names = {s for d in drift.values() for side in ("added", "removed") for s in d[side]}
        self.assertEqual(DRIFT_SECTIONS, names)
        self.assertEqual(CREATE_ONLY_SECTIONS, DRIFT_SECTIONS | {"tasks"})

    def test_unenforced_templates_load(self):
        for name in rules.UNENFORCED_TEMPLATES:
            self.assertTrue(rules.spec_for(name).title or rules.spec_for(name).sections, name)

    def test_reload_updates_containers_in_place(self):
        alias = rules.VALID_HORIZONS
        copy = bootstrap.TMP / "templates-copy"
        shutil.copytree(config.TEMPLATES_DIR, copy)
        story = copy / "work-item-template.md"
        story.write_text(story.read_text(encoding="utf-8").replace("Backlog", "Someday"), encoding="utf-8")
        try:
            rules.reload(copy)
            self.assertIs(alias, rules.VALID_HORIZONS)
            self.assertIn("Someday", alias)
            self.assertNotIn("Backlog", alias)
        finally:
            rules.reload()
        self.assertIn("Backlog", alias)


class FillTests(unittest.TestCase):
    def test_appends_only_missing_sections(self):
        text = "# T\n\n## Problem\n\nx\n\n## Concept\n\ny\n"
        out = ensure_required_sections(text, "idea")
        self.assertTrue(out.startswith(text.rstrip()))
        self.assertIn("## Rough Solution Plan", out)
        self.assertIn("## Key Questions", out)
        self.assertEqual(out.count("## Problem"), 1)
        self.assertEqual(out.count(PLACEHOLDER), 2)

    def test_complete_text_unchanged(self):
        text = "# T\n\n" + "".join(f"## {t}\n\nbody\n\n" for t in rules.required_for("adr"))
        self.assertEqual(ensure_required_sections(text, "adr"), text.rstrip("\n") + "\n")

    def test_unknown_kind_is_noop(self):
        self.assertEqual(ensure_required_sections("# T\n", "nonsense"), "# T\n")


class RegistryTests(unittest.TestCase):
    def test_work_id_counter_persists(self):
        a, b = next_work_id(), next_work_id()
        self.assertEqual((a, b), (WI + "100", WI + "101"))

    def test_normalize(self):
        self.assertEqual(normalize_work_id("wi141"), WI + "141")
        self.assertIsNone(normalize_work_id("some-slug"))

    def test_seed_from_legacy_never_overwrites(self):
        legacy = bootstrap.TMP / "legacy"
        legacy.mkdir()
        (legacy / "tags.json").write_text('{"x": 1}', encoding="ascii")
        self.assertEqual(seed_from_legacy(legacy), [])
        config.TAGS_FILE.unlink()
        self.assertEqual(seed_from_legacy(legacy), ["tags.json"])
        self.assertEqual(config.TAGS_FILE.read_text(encoding="ascii"), '{"x": 1}')
        config.TAGS_FILE.unlink()
        fixture_tree.seed_registry(config.REGISTRY_DIR)


if __name__ == "__main__":
    unittest.main()
