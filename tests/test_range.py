"""Range view against a stubbed HTTP session: every failure reason, and the token never leaking."""
import json
import unittest

import requests

from tests.support import bootstrap, views_fixture as fx

from views import range as range_view

TOKEN = "jwt-secret-value"


class Resp:
    def __init__(self, status=200, payload=None, text=None):
        self.status_code = status
        self._payload, self._text = payload, text

    def json(self):
        if self._text is not None:
            raise ValueError("bad json")
        return self._payload


class Session:
    def __init__(self, routes):
        self.routes, self.urls, self.cookies, self.closed = routes, [], _Jar(), False

    def get(self, url, timeout=None):
        self.urls.append((url, timeout))
        route = self.routes.get(url.rsplit("/api/", 1)[-1].split("/")[2], self.routes.get("*"))
        if isinstance(route, Exception):
            raise route
        return route

    def close(self):
        self.closed = True


class _Jar:
    def __init__(self):
        self.items = []

    def set(self, name, value, domain=None, path=None):
        self.items.append((name, value, domain, path))


def ok(content):
    return Resp(200, {"success": True, "content": content})


class Range(unittest.TestCase):
    def setUp(self):
        fx.set_views({"range": fx.RANGE_BLOCK})

    def tearDown(self):
        range_view.clear()
        fx.set_views(None)

    def connect(self, routes, env="dev"):
        session = Session(routes)
        self.assertEqual(range_view.connect(TOKEN, env, session_factory=lambda: session), {"ok": True})
        return session

    def test_no_token_before_connect(self):
        self.assertEqual(range_view.refresh(), {"ok": False, "reason": "no_token"})
        self.assertEqual(range_view.status(), {"ok": True, "connected": False, "env": None, "environments": ["dev", "qa"]})

    def test_connect_validates_inputs(self):
        self.assertFalse(range_view.connect("", "dev")["ok"])
        self.assertFalse(range_view.connect("   ", "dev")["ok"])
        self.assertFalse(range_view.connect(TOKEN, "prod")["ok"])
        self.assertFalse(range_view.connect(None, "dev")["ok"])
        self.assertFalse(range_view.status()["connected"])

    def test_connect_seeds_a_host_scoped_cookie_and_status_hides_the_token(self):
        session = self.connect({"*": ok({})}, env="qa")
        self.assertEqual(session.cookies.items, [("access_token", TOKEN, "qa.example.test", "/")])
        status = range_view.status()
        self.assertEqual((status["connected"], status["env"]), (True, "qa"))
        self.assertNotIn(TOKEN, json.dumps(status))

    def test_successful_refresh_combines_three_fetches(self):
        session = self.connect({"range-monitoring": ok({"instances": {"total": 4}}),
                                "active-sessions": ok({"total": 2, "by_role": {"a": 2}}),
                                "active-classrooms": ok({"total": 1})})
        result = range_view.refresh()
        self.assertEqual(result["monitoring"]["instances"]["total"], 4)
        self.assertEqual(result["sessions"]["total"], 2)
        self.assertEqual(result["classrooms"]["total"], 1)
        self.assertEqual(len(session.urls), 3)
        self.assertTrue(all(u.startswith("https://dev.example.test/api/logs/analytics/") for u, _ in session.urls))
        self.assertTrue(all(t == (5, 10) for _, t in session.urls))
        self.assertNotIn(TOKEN, json.dumps(result))

    def test_auth_expired_clears_the_session(self):
        session = self.connect({"*": Resp(401)})
        self.assertEqual(range_view.refresh(), {"ok": False, "reason": "auth_expired"})
        self.assertTrue(session.closed)
        self.assertFalse(range_view.status()["connected"])
        self.assertEqual(range_view.refresh()["reason"], "no_token")

    def test_network_error(self):
        self.connect({"*": requests.exceptions.ConnectionError("down " + TOKEN)})
        result = range_view.refresh()
        self.assertEqual(result, {"ok": False, "reason": "network_error"})
        self.assertTrue(range_view.status()["connected"])

    def test_server_error_for_status_and_bad_json_and_non_object(self):
        self.connect({"*": Resp(503)})
        self.assertEqual(range_view.refresh(), {"ok": False, "reason": "server_error", "status": 503})
        self.connect({"*": Resp(200, text="<html>")})
        self.assertEqual(range_view.refresh()["reason"], "server_error")
        self.connect({"*": Resp(200, ["x"])})
        self.assertEqual(range_view.refresh()["reason"], "server_error")
        self.connect({"*": Resp(200, {"success": False})})
        self.assertEqual(range_view.refresh()["reason"], "server_error")

    def test_endpoint_reason_passes_through(self):
        self.connect({"*": Resp(200, {"success": False, "reason": "not_configured", "message": "off"})})
        self.assertEqual(range_view.refresh(), {"ok": False, "reason": "not_configured", "message": "off"})

    def test_secondary_failures_do_not_fail_the_view(self):
        self.connect({"range-monitoring": ok({"a": 1}), "active-sessions": Resp(500), "active-classrooms": ok({"total": 3})})
        result = range_view.refresh()
        self.assertTrue(result["ok"])
        self.assertIsNone(result["sessions"])
        self.assertEqual(result["classrooms"]["total"], 3)

    def test_environment_removed_from_preferences_drops_to_no_token(self):
        self.connect({"*": ok({})})
        fx.set_views(None)
        self.assertEqual(range_view.refresh()["reason"], "no_token")

    def test_token_is_never_logged_or_written(self):
        self.connect({"*": requests.exceptions.ConnectionError("down " + TOKEN)})
        range_view.refresh()
        import config
        for folder in (config.LOG_DIR, config.DATA_DIR):
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix in (".log", ".json"):
                    self.assertNotIn(TOKEN, path.read_text(encoding="utf-8", errors="replace"), str(path))


if __name__ == "__main__":
    unittest.main()
