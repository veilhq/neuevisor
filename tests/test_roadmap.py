"""Roadmap parsing and rollup on fixture docs."""
import unittest
from datetime import date

from tests.support import bootstrap, views_fixture as fx

from views import roadmap
from views.roadmap import markdown as md
from views.roadmap.rollup import rollup


class Markdown(unittest.TestCase):
    def test_phase_ranges(self):
        self.assertEqual(md.parse_phase_range("Oct 2026"), (date(2026, 10, 1), date(2026, 10, 31), False))
        self.assertEqual(md.parse_phase_range("Dec 2026-May 2027"), (date(2026, 12, 1), date(2027, 5, 31), False))
        self.assertEqual(md.parse_phase_range("Oct-Nov 2026"), (date(2026, 10, 1), date(2026, 11, 30), False))
        self.assertEqual(md.parse_phase_range("Aug 2027 on"), (date(2027, 8, 1), None, True))
        self.assertIsNone(md.parse_phase_range("-"))
        self.assertIsNone(md.parse_phase_range("soonish"))

    def test_plan_targets(self):
        self.assertEqual(md.parse_plan_target("Dec 18, 2026"), date(2026, 12, 18))
        self.assertEqual(md.parse_plan_target("Dec 2026"), date(2026, 12, 31))
        self.assertIsNone(md.parse_plan_target("Start Apr 2027"))
        self.assertIsNone(md.parse_plan_target("Feb 31, 2026"))

    def test_clean_cell_and_tables(self):
        self.assertEqual(md.clean_cell("**[Hi](http://x)** `code` ~~gone~~"), "Hi code gone")
        tables = md.read_tables("## H\n\n| a | b |\n|---|---|\n| 1 | x\\|y |\n")
        self.assertEqual(tables[0]["rows"], [["1", "x|y"]])
        self.assertTrue(md.is_struck("**~~x~~**"))


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fx.write_docs()
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK})
        cls.data = roadmap.build(today=date(2026, 12, 17))

    @classmethod
    def tearDownClass(cls):
        fx.set_views(None)

    def test_lanes_and_phases(self):
        lanes = self.data["lanes"]
        self.assertEqual([l["id"] for l in lanes], ["alpha-portal", "beta-service"])
        self.assertEqual(lanes[0]["features"], [101])
        kinds = [p["kind"] for p in lanes[0]["phases"]]
        self.assertEqual(kinds, ["plan", "development", "testing", "maintain"])
        self.assertEqual(lanes[0]["phases"][3]["end"], self.data["domain"]["end"])
        self.assertEqual(lanes[1]["phases"][0]["start"], "2026-12-01")

    def test_milestones_join_plan_and_flag_problems(self):
        by_name = {m["name"]: m for m in self.data["milestones"]}
        beta = by_name["Alpha beta release"]
        self.assertEqual(beta["id"], "alpha-portal-1")
        self.assertEqual(beta["due"], "2026-12-31")
        self.assertTrue(beta["billable"])
        self.assertEqual(beta["plan"], {"names": ["Alpha ready"], "target": "2026-12-18", "status": "At risk"})
        self.assertTrue(by_name["Alpha vendor cut"]["vendor"] and by_name["Alpha vendor cut"]["done"])
        self.assertEqual(by_name["Alpha vendor cut"]["stories"], [11, 12])
        self.assertTrue(by_name["Beta later"]["unscheduled"])
        errors = " | ".join(self.data["errors"])
        self.assertIn("unknown plan milestone 'Missing one'", errors)
        self.assertIn("no phase row", errors)

    def test_plan_stories_and_sprints(self):
        self.assertEqual([s["name"] for s in self.data["sprints"]], ["Sprint 30", "Sprint 31"])
        stories = {s["id"]: s for s in self.data["plan_stories"]}
        self.assertEqual(stories["11"]["sprint_start"], "2026-12-01")
        self.assertEqual(stories["11"]["lane"], "alpha-portal")
        self.assertEqual(stories["21"]["lane"], "beta-service")
        self.assertIsNone(stories["P-1"]["ado_id"])
        self.assertIn("31", stories)
        self.assertNotIn("32", stories)
        self.assertIn("Plan story 32 has no lane", self.data["errors"])

    def test_gates(self):
        ids = [g["id"] for g in self.data["gates"]]
        self.assertEqual(ids, ["Alpha Q1", "Gate 3", "Alpha Q1", "Beta Q1"])
        roadmap_gate = self.data["gates"][0]
        self.assertEqual((roadmap_gate["text"], roadmap_gate["blocks"]), ("pick the vendor", "Alpha beta release"))
        prd_gate = self.data["gates"][2]
        self.assertEqual((prd_gate["owner"], prd_gate["needed_by"], prd_gate["group"]), ("Sam", "Jan", "Alpha PRD"))

    def test_lane_keywords_name_lanes(self):
        block = dict(fx.ROADMAP_BLOCK, lane_keywords={"alpha": r"alpha"})
        fx.set_views({"roadmap": block})
        data = roadmap.build(today=date(2026, 12, 17))
        self.assertEqual(data["lanes"][0]["id"], "alpha")
        self.assertEqual(data["milestones"][0]["lane"], "alpha")
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK})


class Sources(unittest.TestCase):
    def tearDown(self):
        fx.set_views(None)

    def test_not_configured(self):
        fx.set_views(None)
        self.assertEqual(roadmap.build(), {"ok": False, "reason": "not_configured"})

    def test_missing_and_escaping_sources_are_listed_not_raised(self):
        block = dict(fx.ROADMAP_BLOCK, roadmap_doc="fixture/none.md", story_plan_doc="../escape.md",
                     prd_sources=[{"path": "fixture/alpha-prd.md", "prefix": "A"}])
        fx.write_docs()
        fx.set_views({"roadmap": block})
        data = roadmap.build()
        self.assertTrue(data["ok"])
        self.assertEqual(data["lanes"], [])
        self.assertTrue(any("Missing source doc: fixture/none.md" in e for e in data["errors"]))
        self.assertTrue(any("outside the workspace" in e for e in data["errors"]))
        self.assertEqual([g["id"] for g in data["gates"]], ["A Q1"])


class Rollup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fx.write_docs()
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK})
        cls.data = roadmap.build(today=date(2026, 12, 17))
        fx.set_views(None)

    def item(self, id_, state, parent=None, iteration="Sprint 30", points=3):
        return {"id": id_, "title": "t%s" % id_, "type": "User Story", "state": state, "points": points,
                "iteration": iteration, "parent": parent, "url": "u%s" % id_}

    def test_lane_counts_parent_feature_and_plan_story_mapping(self):
        items = [self.item(11, "Closed"), self.item(12, "Active", iteration="Sprint 40"),
                 self.item(500, "Done", parent=101), self.item(501, "Removed", parent=101),
                 self.item(21, "Active", iteration="Sprint 31")]
        out = rollup(self.data, items, {"Sprint 30": ("2026-12-01", "2026-12-14"), "Sprint 40": ("2027-03-01", "2027-03-14"),
                                         "Sprint 31": ("2026-12-15", "2026-12-28")})
        alpha = out["lanes"]["alpha-portal"]
        self.assertEqual((alpha["done_items"], alpha["total_items"], alpha["percent"]), (2, 5, 40))
        self.assertEqual(out["lanes"]["beta-service"]["percent"], 0)
        by_id = {i["id"]: i for i in out["items"]["alpha-portal"]}
        self.assertTrue(by_id[12]["drift"])
        self.assertFalse(by_id[11]["drift"])
        self.assertFalse(by_id["P-1"]["in_ado"])
        self.assertNotIn(501, by_id)

    def test_milestone_progress_by_listed_stories_and_by_date(self):
        out = rollup(self.data, [self.item(11, "Closed"), self.item(12, "Active")])
        self.assertEqual(out["milestones"]["alpha-portal-2"]["percent"], 50)
        self.assertEqual(out["milestones"]["alpha-portal-1"]["planned_total"], 3)
        self.assertEqual(out["milestones"]["alpha-portal-1"]["planned_done"], 1)
        self.assertIsNone(out["milestones"]["beta-service-1"]["percent"])

    def test_duplicate_and_bad_items_are_ignored(self):
        out = rollup(self.data, [self.item(11, "Closed"), self.item(11, "Active"), {"id": "x"}, {}])
        self.assertEqual(out["lanes"]["alpha-portal"]["done_items"], 1)


if __name__ == "__main__":
    unittest.main()
