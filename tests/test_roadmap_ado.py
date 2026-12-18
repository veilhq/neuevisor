"""Roadmap live progress against a stubbed ADO HTTP layer and token source."""
import unittest
from datetime import date
from unittest import mock

from tests.support import bootstrap, views_fixture as fx

from views import roadmap
from views.roadmap import ado


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("http %s" % self.status_code)


class FakeSession:
    """Records requests; answers by URL suffix."""

    def __init__(self, fail_first_with_401=False, broken=()):
        self.headers, self.calls, self.broken = {}, [], set(broken)
        self.fail_first = fail_first_with_401

    def request(self, method, url, params=None, json=None, timeout=None):
        self.calls.append((method, url, params, json, timeout, self.headers.get("Authorization")))
        if self.fail_first:
            self.fail_first = False
            return FakeResponse({}, 401)
        for tail in self.broken:
            if url.endswith(tail):
                return FakeResponse({}, 500)
        if url.endswith("/iterations"):
            return FakeResponse({"value": [
                {"name": "Sprint 30", "attributes": {"startDate": "2026-12-01T00:00:00Z", "finishDate": "2026-12-14T00:00:00Z"}},
                {"name": "Sprint 31", "attributes": {"startDate": "2026-12-15T00:00:00Z", "finishDate": "2026-12-28T00:00:00Z"}},
                {"name": "No dates", "attributes": {}}]})
        if url.endswith("/wiql"):
            return FakeResponse({"workItems": [{"id": 500}, {"id": 501}]})
        ids = [int(i) for i in params["ids"].split(",")]
        states = {11: "Closed", 12: "Active", 21: "Active", 500: "Done", 501: "Removed"}
        return FakeResponse({"value": [{"id": i, "fields": {
            "System.Title": "t%d" % i, "System.State": states.get(i, "New"), "System.WorkItemType": "User Story",
            "System.IterationPath": "Example\\Sprint 31", "System.Parent": 101 if i >= 500 else None,
            "Microsoft.VSTS.Scheduling.StoryPoints": 3}} for i in ids]})


def header(force=False):
    return "Bearer forced" if force else "Bearer stub"


class Progress(unittest.TestCase):
    def setUp(self):
        fx.write_docs()
        fx.set_views({"roadmap": fx.ROADMAP_BLOCK})

    def tearDown(self):
        fx.set_views(None)

    def test_progress_rolls_up_with_stubbed_http(self):
        session = FakeSession()
        with mock.patch("views.roadmap.data.date") as fake_date:
            fake_date.today.return_value = date(2026, 12, 17)
            result = roadmap.refresh(session=session, header_source=header)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["iteration"]["name"], "Sprint 31")
        self.assertEqual(result["lanes"]["alpha-portal"]["done_items"], 2)
        wiql = next(c for c in session.calls if c[1].endswith("/wiql"))
        self.assertIn("IN (101, 102)", wiql[3]["query"])
        self.assertEqual(wiql[2]["$top"], "1000")
        item_call = next(c for c in session.calls if c[1].endswith("/workitems"))
        self.assertEqual(sorted(int(i) for i in item_call[2]["ids"].split(",")), [11, 12, 21, 31, 500, 501])
        self.assertTrue(all(c[1].startswith("https://dev.azure.com/example-org/") for c in session.calls))
        edit = result["items"]["alpha-portal"][0]["url"]
        self.assertTrue(edit.startswith("https://dev.azure.com/example-org/Example/_workitems/edit/"))

    def test_401_retries_once_with_a_forced_token(self):
        session = FakeSession(fail_first_with_401=True)
        result = roadmap.refresh(session=session, header_source=header)
        self.assertTrue(result["ok"])
        self.assertEqual(session.calls[0][5], "Bearer stub")
        self.assertEqual(session.calls[1][5], "Bearer forced")

    def test_iteration_failure_degrades_to_an_error_note(self):
        result = roadmap.refresh(session=FakeSession(broken=["/iterations"]), header_source=header)
        self.assertTrue(result["ok"])
        self.assertIsNone(result["iteration"])
        self.assertEqual(result["errors"], ["Iteration dates unavailable."])

    def test_http_failure_is_a_reason_not_an_exception(self):
        result = roadmap.refresh(session=FakeSession(broken=["/wiql"]), header_source=header)
        self.assertEqual(result["reason"], "ado_error")
        self.assertNotIn("http 500", result["error"])

    def test_missing_auth_reports_auth_reason(self):
        def no_auth(force=False):
            raise ado.AdoError("No Azure CLI on PATH and no ADO_PAT set")
        result = roadmap.refresh(session=FakeSession(), header_source=no_auth)
        self.assertEqual(result["reason"], "auth")

    def test_missing_ado_identity_skips_the_network(self):
        fx.set_views({"roadmap": dict(fx.ROADMAP_BLOCK, ado={"org": "", "project": "", "team": ""})})
        session = FakeSession()
        self.assertEqual(roadmap.refresh(session=session, header_source=header)["reason"], "no_ado_config")
        self.assertEqual(session.calls, [])

    def test_not_configured(self):
        fx.set_views(None)
        self.assertEqual(roadmap.refresh()["reason"], "not_configured")


class TokenSource(unittest.TestCase):
    def setUp(self):
        ado._cache.update(token=None, expires_at=0.0)

    def test_pat_fallback_when_az_is_absent(self):
        with mock.patch.object(ado, "find_az", return_value=None), \
                mock.patch.dict("os.environ", {"ADO_PAT": "secret"}):
            self.assertTrue(ado.auth_header().startswith("Basic "))
        with mock.patch.object(ado, "find_az", return_value=None), mock.patch.dict("os.environ", {"ADO_PAT": ""}):
            with self.assertRaises(ado.AdoError):
                ado.auth_header()

    def test_entra_token_is_cached(self):
        out = '{"accessToken": "tok", "expires_on": "%s"}' % (9999999999)
        with mock.patch.object(ado, "find_az", return_value="az"), \
                mock.patch("subprocess.check_output", return_value=out) as call:
            self.assertEqual(ado.auth_header(), "Bearer tok")
            self.assertEqual(ado.auth_header(), "Bearer tok")
        self.assertEqual(call.call_count, 1)

    def test_bad_az_output_is_an_ado_error(self):
        with mock.patch.object(ado, "find_az", return_value="az"), mock.patch("subprocess.check_output", return_value="nope"):
            with self.assertRaises(ado.AdoError):
                ado.entra_token(force=True)

    def test_org_with_a_slash_is_rejected(self):
        with self.assertRaises(ado.AdoError):
            ado.Client("a/b", session=FakeSession(), header_source=header)


if __name__ == "__main__":
    unittest.main()
