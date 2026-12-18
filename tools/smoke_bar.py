"""Command bar, directory, launcher, help and window checks for the UI smoke run."""
import json
import tempfile
import time
from pathlib import Path

from smoke_support import LINKER_PATH, SMOKE_PATH, Page, record
from tests.support import bootstrap


REFERENCE_PATH = "reference/smoke-codes.md"
REFERENCE_DOC = """# Smoke codes

Quick lookup for the smoke run.

## HTTP

| Code | Meaning |
|------|---------|
| `404` | Not found |
"""
MANY_FOLDER = "smoke-many"
FAKE = {"semantic": "off", "reindex_delay": 0.8}
STUBS: dict[str, list] = {"copied": [], "launched": [], "fullscreen": [], "saved": []}
EXPORT_FILE = Path(tempfile.mkdtemp(prefix="nv-export-")) / "export-smoke.html"


def fake_service(method, path, payload=None, port=None, timeout=60.0):
    """A stand-in index service: keyword hits from a fixed list, semantic mode and state toggled by FAKE."""
    query = (payload or {}).get("query", "")
    if path == "/health":
        return {"state": "ready", "semantic": FAKE["semantic"] == "on", "indexing": False, "chunks": 5, "last_reindex": None}
    if path == "/keyword":
        return {"hits": [{"path": SMOKE_PATH, "section": "Notes", "content": "A note block with %s" % query, "score": 1}] if "zzfake" in query else []}
    if path == "/search":
        if FAKE["semantic"] == "off":
            raise OSError("service offline")
        hits = [{"path": LINKER_PATH, "section": "", "content": "linked doc", "score": 0.8}] if FAKE["semantic"] == "on" else []
        return {"mode": "semantic" if FAKE["semantic"] == "on" else "keyword", "state": "ready" if FAKE["semantic"] == "on" else "loading", "hits": hits}
    if path == "/reindex":
        time.sleep(FAKE["reindex_delay"])
        return {"indexed": 2, "chunks": 7}
    raise OSError("not stubbed " + path)


def type_into_bar(page: Page, text: str) -> None:
    page.js("(function(){var i=document.getElementById('cb-input');i.value=%s;i.dispatchEvent(new Event('input',{bubbles:true}));})()" % json.dumps(text))
    time.sleep(0.2)


def bar_key(page: Page, key: str) -> None:
    page.js("document.getElementById('cb-input').dispatchEvent(new KeyboardEvent('keydown',{key:%s,bubbles:true}))" % json.dumps(key))
    time.sleep(0.3)


def bar_has(page: Page, group: str) -> bool:
    return bool(page.js("CB.items.some(function(i){return i.group===%s;})" % json.dumps(group)))


def check_command_bar(page: Page) -> None:
    page.key("k", ctrl=True)
    record("bar: Ctrl+K opens", page.js("overlayShown(document.getElementById('cb-overlay')) && document.activeElement.id === 'cb-input'"))
    record("bar: empty query lists recent activity, actions and open work", all(bar_has(page, g) for g in ("Recent activity", "Actions", "Open work by status")))
    record("bar: status rows carry a two-digit count", page.js("/^\\d\\d$/.test((document.querySelector('.cb-item .num')||{}).textContent||'')"))
    page.key("k", ctrl=True)
    record("bar: Ctrl+K again closes", page.js("!overlayShown(document.getElementById('cb-overlay'))"))
    page.key("k", ctrl=True)
    time.sleep(0.6)
    record("bar: reopening mid-close leaves it open", page.js("overlayShown(document.getElementById('cb-overlay')) && !document.getElementById('cb-overlay').inert"))
    page.key("k", ctrl=True)
    time.sleep(0.6)
    record("bar: a finished close hides the overlay", page.js("document.getElementById('cb-overlay').hidden"))
    page.key("/")
    record("bar: / opens search mode", page.js("cbDocked() ? (document.activeElement.id === 'cb-input' && CB.mode === 'search') : (overlayShown(document.getElementById('cb-overlay')) && document.getElementById('cb-mode').textContent === 'Search')"))
    page.key("Escape")
    record("bar: Esc closes", page.js("!overlayShown(document.getElementById('cb-overlay'))"))
    page.key(">")
    record("bar: > lists every action", page.js("overlayShown(document.getElementById('cb-overlay')) && document.getElementById('cb-mode').textContent === 'Actions' && document.querySelectorAll('.cb-item').length === visibleActions().length"))
    type_into_bar(page, ">outline")
    record("bar: actions mode filters by label", page.js("document.querySelectorAll('.cb-item').length") == 1)
    page.key("Escape")


def check_jump(page: Page) -> None:
    wid = page.js("S.docs.filter(function(d){return d.workId;})[0].workId")
    page.key("k", ctrl=True)
    type_into_bar(page, wid)
    record("jump: a work ID gives a Jump result", page.wait("CB.label === 'Jump' && CB.items[0].group === 'Jump' && CB.items[0].right === 'ID'", 8))
    bar_key(page, "Enter")
    record("jump: Enter opens the document", page.wait("!!S.doc && S.byPath[S.path].workId === %s" % json.dumps(wid), 15))
    record("jump: the bar closed", page.js("!overlayShown(document.getElementById('cb-overlay'))"))
    page.js("closeDoc()")
    page.key("k", ctrl=True)
    type_into_bar(page, "smoke-diagram")
    page.wait("CB.items.length && CB.items[0].group === 'Jump'", 8)
    record("jump: a file name gives a Jump result", page.js("CB.items[0].right") == "File")
    page.key("Escape")
    page.key("k", ctrl=True)
    type_into_bar(page, "wi-999999")
    record("jump: an unknown ID says so", page.wait("CB.items.some(function(i){return i.kind==='none' && /999999/.test(i.msg);})", 8))
    page.key("Escape")
    page.key("k", ctrl=True)
    type_into_bar(page, MANY_FOLDER)
    dir_idx = "CB.items.findIndex(function(i){return i.kind==='dir' && i.title===%s;})" % json.dumps(MANY_FOLDER)
    record("search: a folder name gives a Folders result", page.wait("%s >= 0 && CB.items[%s].group === 'Folders'" % (dir_idx, dir_idx), 8))
    page.js("cbRun(%s)" % dir_idx)
    record("search: a folder result opens its directory page", page.wait("S.dirPath === %s" % json.dumps(MANY_FOLDER), 10))
    page.js("goHome()")


def check_search(page: Page) -> None:
    FAKE["semantic"] = "off"
    page.key("/")
    type_into_bar(page, "diagram")
    record("search: catalog result opens at the matched section", page.wait("CB.items.some(function(i){return i.kind==='doc' && i.d.path===%s;})" % json.dumps(SMOKE_PATH), 8))
    idx = page.js("CB.items.findIndex(function(i){return i.kind==='doc' && i.d.path===%s;})" % json.dumps(SMOKE_PATH))
    record("search: the result names its section", page.js("CB.items[%d].sub.indexOf('Diagram') >= 0" % idx))
    record("search: offline service shows catalog only", page.js("!CB.items.some(function(i){return i.group==='Semantic';}) && !CB.semLoading"))
    page.js("cbRun(%d)" % idx)
    record("search: the document opened", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20))
    record("search: scrolled to the section", page.wait("S.scrolled === (S.doc.outline.filter(function(o){return o.title==='Diagram';})[0]||{}).id && S.scrolled !== ''", 5))
    page.js("closeDoc()")
    page.key("/")
    type_into_bar(page, "zzfake")
    record("search: a keyword hit from the service lists", page.wait("CB.items.some(function(i){return i.kind==='doc' && i.d.path===%s;})" % json.dumps(SMOKE_PATH), 8))
    page.js("cbRun(CB.items.findIndex(function(i){return i.kind==='doc';}))")
    page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20)
    record("search: a service hit opens at its section", page.wait("S.scrolled === (S.doc.outline.filter(function(o){return o.title==='Notes';})[0]||{}).id && S.scrolled !== ''", 5))
    page.js("closeDoc()")
    FAKE["semantic"] = "loading"
    page.key("/")
    type_into_bar(page, "zzfake")
    record("search: loading service shows the semantic loading row", page.wait("CB.semLoading === true", 8))
    page.key("Escape")
    FAKE["semantic"] = "on"
    page.key("/")
    type_into_bar(page, "zzfake")
    record("search: semantic mode adds the Semantic group", page.wait("CB.items.some(function(i){return i.group==='Semantic';})", 8))
    page.key("Escape")
    FAKE["semantic"] = "off"


def check_reference(page: Page) -> None:
    page.key("k", ctrl=True)
    type_into_bar(page, "404")
    record("reference: an entry appears in the bar", page.wait("CB.items.some(function(i){return i.group==='Reference';})", 8))
    page.js("cbRun(CB.items.findIndex(function(i){return i.group==='Reference';}))")
    time.sleep(0.5)
    record("reference: Enter copies the value", STUBS["copied"] == ["404"], str(STUBS["copied"]))
    record("reference: the bar closed", page.js("!overlayShown(document.getElementById('cb-overlay'))"))


def check_directory(page: Page) -> None:
    page.key("g")
    record("dir: g opens the root page", page.wait("S.dirPath === '' && !!document.querySelector('.dir-title')", 10))
    record("dir: title, description and stats sit above the surface", page.js("!document.querySelector('#surface .dir-title') && !!document.querySelector('.dir-head .dir-title') && !!document.querySelector('.dir-head .dir-stats') && document.querySelector('.dir-desc').textContent.length > 0"))
    record("dir: topbar crumbs, stats and folders show", page.js("!!document.querySelector('#topbar .topbar-crumb') && document.querySelectorAll('.dir-stat').length >= 2 && document.querySelectorAll('.dir-folder').length > 1"))
    page.js("document.querySelector('.dir-folder[data-dir-path=%s]').click()" % json.dumps(MANY_FOLDER))
    record("dir: a folder row drills down", page.wait("S.dirPath === %s" % json.dumps(MANY_FOLDER), 10))
    record("dir: file rows list the newest six", page.js("document.querySelectorAll('.dir-item').length") == 6)
    record("dir: the more line counts the rest", page.js("(document.querySelector('.dir-more')||{}).textContent.indexOf('03 more') === 0"))
    page.key("Backspace")
    record("dir: Backspace goes up", page.wait("S.dirPath === ''", 10))
    page.js("document.querySelector('.dir-folder[data-dir-path=%s]').click()" % json.dumps(MANY_FOLDER))
    page.wait("S.dirPath === %s" % json.dumps(MANY_FOLDER), 10)
    page.js("document.querySelector('.dir-more').click()")
    time.sleep(0.4)
    record("dir: the more line opens browse on that folder", page.js("S.browse && JSON.stringify(S.filters.folder) === %s" % json.dumps(json.dumps([MANY_FOLDER]))))
    record("dir: browse lists the whole folder", page.js("S.vis.length === 9 && document.querySelectorAll('#browse-scroll .row').length === 9"))
    page.key("Escape")
    record("dir: Esc from that browse returns to the folder", page.wait("!S.browse && S.dirPath === %s" % json.dumps(MANY_FOLDER), 10))
    page.js("S.filters = {}")
    page.js("document.querySelector('.dir-item').click()")
    record("dir: a file row opens the document", page.wait("!!S.doc && S.dirPath === null", 15))
    page.js("closeDoc()")


def check_launcher(page: Page) -> None:
    record("apps: the catalog loaded the registry apps", page.js("S.apps.length") > 4)
    record("apps: Neuevisor is first and active", page.js("S.apps[0].id === 'neuevisor' && S.apps[0].active"))
    page.key("a")
    record("apps: a opens the launcher layer", page.wait("document.getElementById('app-launcher').classList.contains('open')", 5))
    record("apps: the layer shows one tile per app", page.js("document.querySelectorAll('#app-launcher .launcher-box').length") == page.js("S.apps.length"))
    page.js("document.querySelector('#app-launcher [data-launch]').click()")
    time.sleep(0.5)
    record("apps: a tile launches through the backend", len(STUBS["launched"]) == 1, str(STUBS["launched"]))
    record("apps: launching closes the layer", page.js("!document.getElementById('app-launcher').classList.contains('open')"))
    page.key("a")
    page.key("Escape")
    record("apps: Esc closes the layer", page.js("!document.getElementById('app-launcher').classList.contains('open')"))


def check_help(page: Page) -> None:
    page.key("?")
    record("help: ? opens the overlay", page.js("overlayShown(document.getElementById('help-overlay'))"))
    record("help: every keyed action is listed", page.js("visibleActions().filter(function(a){return a.keys.length;}).every(function(a){return document.getElementById('help-grid').textContent.indexOf(a.label) >= 0;})"))
    record("help: rows are grouped", page.js("document.querySelectorAll('#help-grid .help-sect').length") >= 4)
    page.key("Escape")
    record("help: Esc closes", page.js("!overlayShown(document.getElementById('help-overlay'))"))


def check_window(page: Page) -> None:
    page.key("f")
    page.key("F11")
    record("window: f and F11 toggle fullscreen", len(STUBS["fullscreen"]) == 2, str(STUBS["fullscreen"]))
    page.js("openDoc(%s)" % json.dumps(SMOKE_PATH))
    page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20)
    page.js("window.__beforeRefresh = 1")
    page.key("r")
    record("window: r covers the page with the splash", page.wait("!!window.__beforeRefresh && !document.getElementById('app-splash').classList.contains('is-gone')", 5))
    record("window: r swaps in a rebuilt page", page.wait("!window.__beforeRefresh && document.documentElement.getAttribute('data-ready') === '1'", 30))
    record("window: the rebuilt page starts under a held splash", page.js("document.getElementById('app-splash').classList.contains('is-held')"))
    record("window: the rebuilt page reopens the doc", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20))
    page.wait("document.getElementById('app-splash').classList.contains('is-leaving')", 10)
    record("window: the refreshed doc lands settled, with no second entrance", page.js("document.getElementById('reader').classList.contains('is-settled') && !document.querySelector('#reader .reader-ghost')"))
    record("window: the splash lifts after the refresh", page.wait("document.getElementById('app-splash').classList.contains('is-gone')", 10))
    page.js("document.querySelector('.doc-body > section.doc-section:last-of-type .section-toggle').click(); document.getElementById('surface').scrollTop = 40; window.__beforeLive = 1")
    live_path = bootstrap.WORKSPACE / SMOKE_PATH
    original = live_path.read_text(encoding="utf-8")
    live_path.write_text(original.replace("A note block.", "A live-updated note block."), encoding="utf-8")
    page.js("liveUpdate([%s])" % json.dumps(SMOKE_PATH))
    record("live: a watched change re-renders the open doc in place", page.wait("document.querySelector('.doc-body').textContent.indexOf('live-updated') >= 0 && window.__beforeLive === 1", 10))
    record("live: the update keeps open sections, scroll and the settled reader", page.js("document.querySelector('.doc-body > section.doc-section:last-of-type').classList.contains('is-open') && document.getElementById('surface').scrollTop > 0 && document.getElementById('reader').classList.contains('is-settled')"))
    record("live: the update shows one toast", page.js("document.body.textContent.indexOf('Updated: ') >= 0"))
    live_path.write_text(original, encoding="utf-8")
    record("window: the reindex finishes", page.wait("S.reindexing === false && document.querySelector('.doc-readout').textContent.indexOf('Reindexing') < 0", 20))
    page.wait("document.querySelector('pre.mermaid[data-rendered] svg')", 60)
    page.key("x")
    record("window: x exports through the save dialog", wait_file(EXPORT_FILE))
    html = EXPORT_FILE.read_text(encoding="utf-8") if EXPORT_FILE.exists() else ""
    record("window: the export holds the document", "Smoke diagram" in html and "<svg" in html)
    record("window: the export carries no live script or handler", not live_script(html))
    page.js("closeDoc()")


def live_script(page_html: str) -> bool:
    """True when the exported page has a script element or an on* attribute outside displayed text."""
    from html.parser import HTMLParser
    found = []

    class Scan(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "script" or any(name.startswith("on") for name, _ in attrs):
                found.append(tag)

    Scan().feed(page_html)
    return bool(found)


def wait_file(path: Path, timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if path.exists() and path.stat().st_size > 0:
            return True
        time.sleep(0.2)
    return False
