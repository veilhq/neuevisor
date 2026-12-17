"""Validate package: single and whole-tree validation, required sections and template drift."""
import unittest

from tests.support import bootstrap  # noqa: F401

from core.docs.catalog import rebuild_index
from core.validate.template_drift import check_template_drift
from core.validate.validation import validate_all, validate_single


class Validate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rebuild_index()

    def test_missing_sections_are_reported(self):
        res = validate_single("ideas/bad-no-sections.md")
        self.assertFalse(res["valid"])
        self.assertIn("structure-missing-section", {v["rule"] for v in res["violations"]})

    def test_missing_metadata_is_reported_with_rule_ids(self):
        res = validate_single("context/bad-bold-meta.md")
        rules_hit = {v["rule"] for v in res["violations"]}
        self.assertEqual(rules_hit, {"metadata-missing-created", "metadata-missing-updated"})

    def test_unknown_file_is_an_error(self):
        self.assertIn("not found", validate_single("nope.md")["error"])

    def test_valid_work_item_has_no_violations(self):
        self.assertTrue(validate_single("work/to-do/access-control-story-1.md")["valid"])

    def test_validate_all_groups_violations_by_file(self):
        res = validate_all()
        self.assertGreater(res["total_documents"], 10)
        self.assertIn("ideas/bad-no-sections.md", res["violations_by_file"])

    def test_templates_and_rules_are_in_sync(self):
        res = check_template_drift()
        self.assertTrue(res["in_sync"], res)
        self.assertEqual(res["drift_detected"], [])


if __name__ == "__main__":
    unittest.main()
