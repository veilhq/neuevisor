"""Roadmap, Range and Logs checks for the UI smoke run: stubbed range session, ADO progress and log folders."""
import json
import time
from contextlib import ExitStack
from unittest import mock

import requests

import config
from smoke_bar import STUBS, bar_key, type_into_bar
from smoke_support import SMOKE_PATH, Page, record
from tests.support import bootstrap, views_fixture
from views import logs
from views.range import service
from views.roadmap import data as roadmap_data, rollup

FAKES = {"range_mode": "ok", "range_calls": 0, "range_cookie": None, "progress_mode": "ok", "tail_calls": 0}
TOKEN = "smoke-token-value"
LOG_WS = bootstrap.TMP / "smoke-ws-logs"
LOG_OWN = bootstrap.TMP / "smoke-own-logs"
RANGE_BODIES = {
    "range-monitoring": {"instances": {"total_db_instances": 7, "state_counts": {"running": 4, "available": 2, "booting": 1},
                                       "label_counts": {"Kali": 4, "Ubuntu": 3}},
                         "participants": {"using_instances": 5}, "classrooms": {"using_instances": 2},
                         "security_groups": {"in_ec2": 3, "in_dynamo": 4}, "orphans": {"instances": [1]}},
    "active-sessions": {"total": 9, "by_role": {"student": 7, "educator": 2}},
    "active-classrooms": {"total": 2},
}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeCookies:
    def set(self, name, value, domain=None, path=None):
        FAKES["range_cookie"] = (name, value == TOKEN, domain)


class FakeSession:
    def __init__(self):
        self.cookies = FakeCookies()

    def get(self, url, timeout=None):
        mode = FAKES["range_mode"]
        if mode == "net":
            raise requests.exceptions.ConnectionError("down")
        if mode == "401":
            return FakeResponse(401, {})
        key = url.rstrip("/").rsplit("/", 1)[-1]
        if key == "range-monitoring":
            FAKES["range_calls"] += 1
        return FakeResponse(200, {"success": True, "content": RANGE_BODIES[key]})

    def close(self):
        pass


def fake_progress():
    if FAKES["progress_mode"] != "ok":
        return {"ok": False, "reason": "auth", "error": "no sign-in"}
    items = [{"id": 11, "title": "Done story", "type": "User Story", "state": "Closed", "points": 3, "iteration": "Sprint 5", "parent": 101, "url": ""},
             {"id": 12, "title": "Open story", "type": "User Story", "state": "Active", "points": 3, "iteration": "Sprint 5", "parent": 101, "url": ""}]
    out = rollup.rollup(roadmap_data.build(), items, {})
    return {"ok": True, "fetched": "2026-12-17 12:00", "iteration": {"name": "Sprint 5", "start": "2026-12-07", "end": "2026-12-18"},
            "lanes": out["lanes"], "milestones": out["milestones"], "items": out["items"], "errors": []}


def counted_tail(real):
    def tail(source, name, offset=None):
        FAKES["tail_calls"] += 1
        return real(source, name, offset)
    return tail


def view_stubs(ctx: ExitStack) -> None:
    """Range session, ADO progress and the two log folders replaced for the run."""
    for folder in (LOG_WS, LOG_OWN):
        folder.mkdir(parents=True, exist_ok=True)
    (LOG_WS / "app.log").write_text("2026-12-17 info start\n2026-12-17 ERROR broke it\n2026-12-17 info done\n", encoding="utf-8")
    (LOG_WS / "app.log.1").write_text("old backup\n", encoding="utf-8")
    (LOG_OWN / "neuevisor.log").write_text("own line\n", encoding="utf-8")
    ctx.enter_context(mock.patch.object(config, "WORKSPACE_LOG_DIR", LOG_WS))
    ctx.enter_context(mock.patch.object(config, "LOG_DIR", LOG_OWN))
    ctx.enter_context(mock.patch.object(service, "_new_session", FakeSession))
    ctx.enter_context(mock.patch("bridge.api.roadmap.refresh", fake_progress))
    ctx.enter_context(mock.patch.object(logs, "tail_log", counted_tail(logs.tail_log)))


def bar_labels(page: Page) -> list:
    page.key("k", ctrl=True)
    type_into_bar(page, ">")
    labels = page.js("CB.items.filter(function(i){return i.kind==='action';}).map(function(i){return i.title;})")
    page.key("Escape")
    return labels


def check_views_hidden(page: Page) -> None:
    record("views: unconfigured Roadmap and Range are not offered", page.js("!S.views.roadmap && S.views.range.length === 0"))
    labels = bar_labels(page)
    record("views: the command bar hides Roadmap and Range until configured", "Open the roadmap" not in labels and "Open the range dashboard" not in labels, str(labels))
    record("views: Logs is always in the command bar", "Open the logs" in labels, str(labels))
    page.key("Escape")


def configure(page: Page) -> None:
    views_fixture.write_docs()
    views_fixture.set_views({"roadmap": views_fixture.ROADMAP_BLOCK, "range": views_fixture.RANGE_BLOCK})
    page.js("bridge('views_available').then(function(v){ S.views = v; })")
    page.wait("S.views.roadmap && S.views.range.length === 2", 5)


def check_views_open(page: Page) -> None:
    configure(page)
    labels = bar_labels(page)
    record("views: once configured the command bar lists all three", all(l in labels for l in ("Open the roadmap", "Open the range dashboard", "Open the logs")), str(labels))
    page.key("k", ctrl=True)
    type_into_bar(page, "range dashboard")
    bar_key(page, "Enter")
    record("views: the command bar opens Range in the reader", page.wait("!!S.view && S.view.id === 'range' && !!document.querySelector('#reader .view-range .dir-surface')", 5))
    record("views: the topbar names the view", page.js("document.querySelector('#topbar .topbar-here').textContent") == "Range")
    page.key("Escape")
    record("views: Esc leaves a view like a doc", page.wait("!S.view && !!document.querySelector('.reader-empty') && !document.querySelector('.dir-view')", 5))
    page.key("l")
    record("views: l opens Logs", page.wait("!!S.view && S.view.id === 'logs'", 5))
    page.key("l")
    record("views: l again leaves Logs", page.wait("!S.view && !!document.querySelector('.reader-empty')", 5))
    page.key("?")
    help_text = page.js("document.getElementById('help-grid').textContent")
    record("views: the ? overlay lists every view", all(w in help_text for w in ("Open the roadmap", "Open the range dashboard", "Open the logs")))
    record("views: the ? overlay shows the l key", page.js("!!Array.prototype.filter.call(document.querySelectorAll('#help-grid .help-row'), function(r){return r.textContent.indexOf('Open the logs') >= 0 && !!r.querySelector('.kbd');})[0]"))
    page.key("Escape")
    page.js("openView('logs')")
    page.wait("!!S.view", 5)
    page.js("openDoc(%s)" % json.dumps(SMOKE_PATH))
    record("views: opening a doc leaves the view", page.wait("!S.view && !!S.doc && !document.querySelector('.view-logs')", 20))
    page.key("Escape")
    page.wait("!S.doc", 5)


def check_roadmap(page: Page) -> None:
    FAKES["progress_mode"] = "ok"
    page.js("openView('roadmap')")
    record("roadmap: lanes show on the timeline", page.wait("document.querySelectorAll('#road-timeline .viz-timeline-lane').length === 2", 10))
    record("roadmap: phases draw as spans", page.js("document.querySelectorAll('#road-timeline .viz-timeline-span').length") >= 3)
    record("roadmap: milestones draw as markers with Phosphor icons", page.js("document.querySelectorAll('#road-timeline .viz-timeline-marker svg.ic').length > 0 && !document.querySelector('#road-timeline i[data-lucide]')"))
    record("roadmap: unscheduled milestones are grouped under the timeline", page.js("document.querySelectorAll('#road-unscheduled .road-row').length >= 1 && document.getElementById('road-unscheduled').textContent.indexOf('to be scheduled') >= 0"))
    record("roadmap: the current sprint shows", page.wait("document.querySelector('.road-sprint-now') && document.querySelector('.road-sprint-now').textContent === 'Sprint 5'", 10))
    record("roadmap: attention and gates sit side by side", page.js("!!document.querySelector('.road-pair #road-attention') && !!document.querySelector('.road-pair .road-gates')"))
    record("roadmap: open gates are listed", page.js("document.querySelectorAll('.road-gates .road-row').length") >= 1)
    record("roadmap: a problem in one source is noted while the rest renders", page.js("/note/.test(document.getElementById('road-status').textContent)"))
    record("roadmap: live progress fills in after the page renders", page.wait("/% done/.test(document.querySelector('.viz-timeline-lane .viz-timeline-name-sub').textContent)", 10))
    record("roadmap: the status line names the source", page.js("document.getElementById('road-status').textContent.indexOf('Live ADO progress') >= 0"))
    page.js("document.querySelector('#road-timeline .viz-timeline-lane .viz-timeline-name').click()")
    record("roadmap: a lane opens its drilldown", page.wait("roadDetailOpen() && !!document.querySelector('#road-panel .road-detail-title')", 5))
    page.key("Escape")
    record("roadmap: Esc closes the drilldown and stays in the view", page.wait("!roadDetailOpen() && !!S.view && S.view.id === 'roadmap'", 5))
    FAKES["progress_mode"] = "auth"
    page.js("openView('roadmap')")
    record("roadmap: without a sign-in the doc-only roadmap shows with a message", page.wait(
        "document.getElementById('road-status') && document.getElementById('road-status').textContent.indexOf('unavailable') >= 0 && document.querySelectorAll('#road-timeline .viz-timeline-lane').length === 2", 10))
    page.key("Escape")
    page.wait("!S.view", 5)


def check_range(page: Page) -> None:
    page.js("RANGE_POLL_MS = 400; openView('range')")
    record("range: before sign-in it asks for the environment and token", page.wait(
        "!!document.getElementById('range-env') && document.getElementById('range-token').type === 'password' && document.querySelectorAll('#range-env option').length === 2", 10))
    page.js("document.getElementById('range-token').value = %s; document.getElementById('range-env').value = 'qa';"
            "document.getElementById('range-auth').dispatchEvent(new Event('submit', {cancelable: true, bubbles: true}))" % json.dumps(TOKEN))
    record("range: after sign-in the six counts show", page.wait("document.querySelectorAll('#range-kpis .kpi-tile').length === 6", 10))
    record("range: counts use two-digit readouts", page.js("document.querySelector('#kpi-instances .kpi-tile-value').textContent") == "07")
    record("range: the three charts render", page.wait("['range-ami', 'range-status', 'range-roles'].every(function(id){return document.getElementById(id).children.length > 0;})", 5))
    record("range: the token was seeded for the chosen environment and is not left in the page", FAKES["range_cookie"] == ("access_token", True, "qa.example.test")
           and page.js("document.body.innerHTML.indexOf(%s) < 0 && !document.getElementById('range-token')" % json.dumps(TOKEN)))
    first = FAKES["range_calls"]
    record("range: the dashboard refreshes while open", _grows(lambda: FAKES["range_calls"], first), str(FAKES["range_calls"]))
    FAKES["range_mode"] = "net"
    record("range: a network failure shows a message without signing out", page.wait(
        "document.getElementById('range-notice').textContent.indexOf('Could not reach') >= 0 && !!document.getElementById('range-kpis')", 5))
    FAKES["range_mode"] = "401"
    record("range: an expired session returns to the sign-in prompt", page.wait(
        "!!document.getElementById('range-auth') && document.getElementById('range-notice').textContent.indexOf('Session expired') >= 0", 5))
    FAKES["range_mode"] = "ok"
    page.key("Escape")
    page.wait("!S.view", 5)
    page.js("openView('range')")
    record("range: with no session the prompt shows again", page.wait("!!document.getElementById('range-auth')", 5))
    page.js("document.getElementById('range-token').value = %s;document.getElementById('range-auth').dispatchEvent(new Event('submit', {cancelable: true, bubbles: true}))" % json.dumps(TOKEN))
    page.wait("!!document.getElementById('range-kpis')", 10)
    page.key("Escape")
    page.wait("!S.view", 5)
    seen = FAKES["range_calls"]
    time.sleep(1.2)
    record("range: polling stops when the view closes", FAKES["range_calls"] == seen, "%s -> %s" % (seen, FAKES["range_calls"]))
    page.js("RANGE_POLL_MS = 30000")


def _grows(read, base, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end:
        if read() > base:
            return True
        time.sleep(0.2)
    return False


def check_logs(page: Page) -> None:
    page.js("LOG_POLL_MS = 300; openView('logs')")
    record("logs: both folders are listed without rotation backups", page.wait(
        "Array.prototype.map.call(document.querySelectorAll('.log-file-name'), function(n){return n.textContent;}).sort().join() === 'app.log,neuevisor.log'", 10))
    page.js("document.querySelector('[data-log-name=\"app.log\"]').click()")
    record("logs: choosing a file shows its recent lines", page.wait("document.querySelectorAll('#log-lines .log-line').length === 3", 5))
    with open(LOG_WS / "app.log", "a", encoding="utf-8") as fh:
        fh.write("2026-12-17 info appended line\n")
    record("logs: new lines append while the view is open", page.wait("document.querySelectorAll('#log-lines .log-line').length === 4", 5))
    page.js("(function(){var q=document.getElementById('log-q');q.value='error';q.dispatchEvent(new Event('input',{bubbles:true}));})()")
    record("logs: lines filter by text", page.js("document.querySelectorAll('#log-lines .log-line').length") == 1
           and "ERROR" in page.js("document.querySelector('#log-lines .log-line').textContent"))
    STUBS["copied"].clear()
    page.js("document.querySelector('#log-lines .log-line').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}))")
    record("logs: double-clicking a line copies it", _grows(lambda: int(any("ERROR broke it" in c for c in STUBS["copied"])), 0, 3.0), str(STUBS["copied"]))
    page.key("Escape")
    page.wait("!S.view", 5)
    seen = FAKES["tail_calls"]
    time.sleep(1.0)
    record("logs: polling stops when the view closes", FAKES["tail_calls"] == seen, "%s -> %s" % (seen, FAKES["tail_calls"]))
    page.js("LOG_POLL_MS = 2000")
    record("views: no csp violations while the views ran", page.js("window.__csp.length") == 0, str(page.js("window.__csp")))
