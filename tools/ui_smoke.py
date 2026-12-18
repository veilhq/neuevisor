"""UI smoke run: opens the real window over a fixture tree and checks the shell through evaluate_js.

Usage: python tools/ui_smoke.py   (exit 0 when every check passes)
"""
import json
import re
import sys
import time
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from tests.support import bootstrap  # noqa: E402  (builds the fixture tree and points config at it)

import config  # noqa: E402
import shell_build  # noqa: E402
from smoke_bar import (EXPORT_FILE, MANY_FOLDER, REFERENCE_DOC, REFERENCE_PATH, STUBS, check_command_bar, check_directory,  # noqa: E402
                       check_help, check_jump, check_launcher, check_reference, check_search, check_window, fake_service)
from smoke_actions import (check_create, check_drop, check_editor, check_organize, check_scratch,  # noqa: E402
                           check_setup, check_writeback)
from smoke_views import check_logs, check_range, check_roadmap, check_views_hidden, check_views_open, view_stubs  # noqa: E402
from smoke_settings import check_settings, settings_stubs  # noqa: E402
from smoke_support import LINKER_PATH, SMOKE_PATH, Page, finished, record, results  # noqa: E402
from bridge.api import NeuevisorAPI  # noqa: E402
from core.docs import catalog  # noqa: E402

SMOKE_DOC = """# Smoke diagram

A document with a diagram, tasks, a script and an event handler.

- Created: 2026-12-10 09:00
- Updated: 2026-12-16 09:00
- Tags: smoke, render
- Kind: Spike
- Type: Professional
- Status: In Progress
- Project: Portal
- Horizon: Sprint

---

## Overview

Plain text with a cited claim [1] and a link to [another doc](/research/index.html) and an external [site](https://example.com).

<script>window.__pwned = 1;</script>

<img src="x" onerror="window.__pwned = 2">

---

## Diagram

```mermaid
graph TD
  A[Start] --> B[Finish]
```

---

## Tasks

- [x] Done task
- [ ] Open task

---

## Notes

> [!NOTE]
> A note block.

---

## Sources

1. A cited source [1]
"""
LINKER_DOC = """# Smoke linker

A document that links to [the diagram](../to-do/smoke-diagram.md).

- Created: 2026-12-10 09:00
- Updated: 2026-12-16 09:00
- Tags: smoke
- Kind: Spike
- Type: Professional
- Status: To Do
- Project: Portal
- Horizon: Sprint
"""
def check_launch(page: Page) -> None:
    ready = page.wait("document.documentElement.getAttribute('data-ready') === '1' && S.docs.length > 0", 40)
    record("launch: shell ready with the catalog loaded", ready)
    record("launch: the boot splash lifts once ready", page.wait("document.getElementById('app-splash').classList.contains('is-gone') && document.documentElement.getAttribute('data-splash-done') === '1'", 5))
    record("launch: empty reader shows the wordmark", page.js("!!document.querySelector('.reader-empty svg.brand-wordmark')"))
    record("launch: the empty reader carries no launcher row", page.js("!document.querySelector('.reader-empty .launcher-row')"))
    record("launch: body uses the HyperKit mono face", page.js("(function(){var n=function(s){return s.replace(/[\"' ]/g,'');};return n(getComputedStyle(document.body).fontFamily)===n(getComputedStyle(document.documentElement).getPropertyValue('--font'));})()"))
    record("launch: a bare button has no native fill and inherits the font", page.js("(function(){var b=document.createElement('button');document.body.appendChild(b);var s=getComputedStyle(b),ok=s.backgroundColor==='rgba(0, 0, 0, 0)'&&s.fontFamily===getComputedStyle(document.body).fontFamily;b.remove();return ok;})()"))
    page.js("window.__csp = []; document.addEventListener('securitypolicyviolation', function (e) { window.__csp.push(e.violatedDirective + ' ' + e.blockedURI); });")


def check_browse(page: Page) -> None:
    page.key("z")
    record("browse: z opens the page", page.js("S.browse && !!document.querySelector('#reader .browse-layout')"))
    record("browse: topbar names the page", page.js("document.querySelector('#topbar .topbar-here').textContent") == "Browse")
    rows = page.js("document.querySelectorAll('#browse-scroll .row').length")
    record("browse: every doc is listed up to the first batch", rows == min(page.js("S.docs.length"), page.js("BROWSE_BATCH")), str(rows))
    record("browse: facet groups in the rail", page.js("document.querySelectorAll('#facet-rail .facet').length") >= 3)
    record("browse: facet options show counts", page.js("!!document.querySelector('#facet-rail .facet-opt .facet-count')"))
    before = page.js("S.vis.length")
    page.wait("document.getElementById('reader').classList.contains('is-settled')", 5)
    page.js("Array.prototype.filter.call(document.querySelectorAll('[data-facet=type]'), function (b) { return +b.querySelector('.facet-count').textContent < S.vis.length; })[0].click()")
    time.sleep(0.2)
    after = page.js("S.vis.length")
    record("browse: a facet narrows the list", 0 < after < before, f"{before} -> {after}")
    record("browse: the narrowed list cascades in", page.js(
        "document.getElementById('browse-scroll').classList.contains('is-refiltered')"
        " && getComputedStyle(document.querySelector('#browse-scroll .row')).animationName === 'fadeSlideIn'"))
    record("browse: the facet shows as selected with a check", page.js("!!document.querySelector('[data-facet=type].is-on svg')"))
    record("browse: the active filter shows as a removable chip", page.js("!!document.querySelector('#browse-active [data-unfilter=type]')"))
    page.js("document.getElementById('clear-btn').click()")
    time.sleep(0.2)
    record("browse: clear restores the list", page.js("S.vis.length") == before)
    page.js("var q = document.getElementById('browse-q'); q.focus(); q.value = 'smoke'; q.dispatchEvent(new Event('input'))")
    time.sleep(0.2)
    record("browse: the title filter narrows the list", 0 < page.js("S.vis.length") < before)
    record("browse: typing keeps focus in the filter", page.js("document.activeElement.id") == "browse-q")
    page.js("var q = document.getElementById('browse-q'); q.value = ''; q.dispatchEvent(new Event('input')); q.blur()")
    page.js("document.querySelector('[data-sort=title]').click()")
    time.sleep(0.2)
    titles = page.js("S.vis.slice(0, 5).map(function (p) { return S.byPath[p].title; })")
    record("browse: title sort orders the list", titles == sorted(titles, key=str.lower), str(titles))
    page.js("document.querySelector('[data-sort=updated]').click()")
    page.js("setCursor(0, false)")
    page.key("ArrowDown")
    record("browse: arrow moves the cursor", page.js("S.cursor") == 1)
    page.js("document.querySelector('[data-facet=type]').focus()")
    page.js("document.querySelector('[data-facet=type]').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
    time.sleep(0.2)
    record("browse: Enter on a facet does not open a doc", page.js("!S.doc && S.browse"))
    page.key("Escape")
    record("browse: Esc goes home", page.wait("!S.browse && !!document.querySelector('.reader-empty')", 5))
    page.js("S.filters = {}")


def check_enter_open(page: Page) -> None:
    page.key("z")
    page.js("setCursor(S.vis.indexOf(%s), false)" % json.dumps(LINKER_PATH))
    page.key("Enter")
    record("browse: Enter opens the doc under the cursor", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(LINKER_PATH), 20))
    record("browse: opening a doc leaves the page", page.js("!S.browse && !document.querySelector('.browse-layout')"))
    page.key("Escape")
    record("browse: Esc from that doc returns to browse on the same row", page.wait("S.browse && S.vis[S.cursor] === %s" % json.dumps(LINKER_PATH), 5))
    page.key("Escape")
    page.wait("!S.browse", 5)


def check_document(page: Page) -> None:
    page.js("openDoc(%s)" % json.dumps(SMOKE_PATH))
    record("doc: opens", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20))
    record("doc: title", page.js("document.querySelector('.doc-title-row h1').textContent").endswith("Smoke diagram"))
    record("doc: header chip strip", page.js("document.querySelectorAll('.doc-header-chips .status-chip').length") >= 2)
    record("doc: status chip", page.js("!!document.querySelector('.doc-header-chips .doc-header-chip-status')"))
    record("doc: drift and freshness readout", page.js("document.querySelectorAll('.doc-header-extras .doc-readout .readout-item').length") == 2)
    page.js("FRESH_POLL_MS = 50; S.doc.freshness = {state: 'behind'}; window.__freshProbe = {state: 'current', indexed_at: null};"
            "window.__realBridge = bridge; bridge = function (n, p) { return n === 'open_doc' ? __realBridge(n, p).then(function (d) {"
            " d.freshness = __freshProbe; return d; }) : __realBridge.apply(null, arguments); }; setReindexing(false); watchFreshness();")
    record("doc: a stale index shows as behind", page.js("document.querySelector('.doc-readout').textContent.indexOf('Index behind') >= 0"))
    record("doc: a behind readout re-checks until the index catches up",
           page.wait("document.querySelector('.doc-readout .readout-item.ok:last-child') !== null", 5))
    page.js("bridge = __realBridge; FRESH_POLL_MS = 3000;")
    record("doc: task list icons", page.js("document.querySelectorAll('.doc-body .task svg.ic').length") == 2)
    record("doc: admonition icon", page.js("!!document.querySelector('.admonition-icon svg.ic')"))
    record("doc: mermaid renders", page.wait("!!document.querySelector('pre.mermaid[data-rendered] svg')", 60))
    record("doc: script and handler do not run", page.js("typeof window.__pwned") == "undefined")
    record("doc: no script element in the body", page.js("document.querySelectorAll('.doc-body script').length") == 0)
    record("doc: links stay in the app", page.js("!!document.querySelector('.doc-body a[data-doc]')"))
    record("doc: citation links to Sources", page.js("(function(){var a=document.querySelector('.doc-body a.citation');return !!a&&!!document.getElementById(a.getAttribute('href').slice(1));})()"))
    record("doc: script text is shown, not run", page.js("document.querySelector('.doc-body').textContent.indexOf('__pwned') >= 0"))
    record("doc: connections panel", page.js("!!document.querySelector('.doc-foot .connections-section .backlink-open[data-open]')"))
    fold = "Array.prototype.map.call(document.querySelectorAll('.doc-body > section'),function(s){return s.classList.contains('is-open')?1:0;}).join('')"
    record("doc: only the first section starts open", re.fullmatch(r"10+", page.js(fold) or "") is not None, str(page.js(fold)))
    page.js("document.querySelectorAll('.doc-body .section-toggle')[1].click()")
    record("doc: a section header opens its section", page.js("document.querySelectorAll('.doc-body > section')[1].classList.contains('is-open') && getComputedStyle(document.querySelectorAll('.doc-body .section-body')[1]).display !== 'none'"))
    page.js("document.querySelectorAll('.doc-body .section-toggle')[1].click()")
    record("doc: clicking again folds it", page.js("document.querySelectorAll('.doc-body .section-toggle')[1].getAttribute('aria-expanded')") == "false")
    before = len(STUBS["copied"])
    page.js("document.querySelectorAll('.doc-body .section-copy')[1].click()")
    end = time.time() + 5
    while len(STUBS["copied"]) <= before and time.time() < end:
        time.sleep(0.05)
    copied = len(STUBS["copied"]) > before
    record("doc: section copy sends the section markdown", copied and "## " not in STUBS["copied"][-1].split("\n")[0], repr(STUBS["copied"][before:]))
    record("doc: section copy leaves the section folded", page.js("document.querySelectorAll('.doc-body .section-toggle')[1].getAttribute('aria-expanded')") == "false")
    del STUBS["copied"][before:]
    record("doc: no csp violations so far", page.js("window.__csp.length") == 0, str(page.js("window.__csp")))


def check_view_keys(page: Page) -> None:
    page.key("m")
    record("outline: m shows it", page.js("document.getElementById('surface').dataset.outline") == "on"
           and page.js("getComputedStyle(document.querySelector('.outline')).visibility") == "visible")
    record("outline: an active section", page.js("!!document.querySelector('.outline-item.is-active')"))
    page.js("document.querySelectorAll('.outline-item')[1].click()")
    time.sleep(0.3)
    record("outline: item scrolls to its section", page.js("document.getElementById('surface').scrollTop") > 0)
    record("outline: jumping opens a folded section", page.js("document.getElementById(document.querySelectorAll('.outline-item')[1].dataset.sec).closest('section').classList.contains('is-open')"))
    page.key("m")
    record("outline: m hides it", page.js("document.getElementById('surface').dataset.outline") == "off")
    record("outline: hiding fades it out, then the column closes",
           page.wait("getComputedStyle(document.querySelector('.outline')).visibility === 'hidden' && Math.abs(document.querySelector('.doc-main').getBoundingClientRect().left - document.querySelector('.doc-layout').getBoundingClientRect().left) < 1", 3))
    page.key("w")
    record("width: w narrows", page.js("document.documentElement.dataset.width") == "narrow")
    page.key("w")
    record("width: w restores", page.js("document.documentElement.dataset.width") == "full")
    base = page.js("parseFloat(document.documentElement.style.fontSize)")
    page.key("+")
    up = page.js("parseFloat(document.documentElement.style.fontSize)")
    page.key("-")
    page.key("-")
    down = page.js("parseFloat(document.documentElement.style.fontSize)")
    page.key("0")
    record("zoom: + and - change the size", up > base > down, f"{down} {base} {up}")
    record("zoom: 0 resets", page.js("parseFloat(document.documentElement.style.fontSize)") == base)


def check_close(page: Page) -> None:
    record("topbar: shows over an open doc with its path and actions", page.js("!document.getElementById('topbar').hidden && !!document.querySelector('#topbar .topbar-here') && document.querySelectorAll('#topbar [data-act]').length === 3"))
    page.key("F4", ctrl=True)
    record("close: Ctrl+F4 closes the doc", page.js("!S.doc && !!document.querySelector('.reader-empty')"))
    record("topbar: hides on the empty reader", page.js("document.getElementById('topbar').hidden"))
    page.key("g")
    page.wait("S.dirPath === ''", 10)
    page.key("Escape")
    record("home: Esc leaves a directory page for the empty reader", page.wait("S.dirPath === null && !!document.querySelector('.reader-empty')", 5))
    page.key("g")
    page.wait("S.dirPath === ''", 10)
    page.js("document.getElementById('home-btn').click()")
    record("home: the home mark leaves a directory page", page.wait("S.dirPath === null && !!document.querySelector('.reader-empty')", 5))
    record("home: the page uses the accent cursor, not the native one", page.js("getComputedStyle(document.body).cursor.startsWith('url(')"),
           str(page.js("getComputedStyle(document.body).cursor.slice(0,40)")))
    page.key("z")
    page.key("Escape")
    record("close: Esc from browse lands on the empty reader", page.wait("!S.browse && !!document.querySelector('.reader-empty')", 5))
    record("csp: no violations in the run", page.js("window.__csp.length") == 0, str(page.js("window.__csp")))


ACTION_STEPS = (check_setup, check_editor, check_writeback, check_create, check_organize, check_scratch, check_drop)


def run_checks(window) -> None:
    page = Page(window)
    try:
        for step in (check_launch, check_browse, check_enter_open, check_document, check_view_keys, check_close,
                     check_command_bar, check_jump, check_search, check_reference, check_directory, check_launcher,
                     check_help, check_views_hidden, check_views_open, check_roadmap, check_range, check_logs,
                     check_settings, check_window, *ACTION_STEPS):
            step(page)
    except Exception as exc:  # noqa: BLE001 - report any harness failure as a failed check
        record("harness", False, repr(exc))
    finally:
        finished.set()
        window.destroy()


def stubbed_world():
    """No real service, clipboard, window mode, save dialog or app launch during the run."""
    from bridge import runtime
    from core.apps import launcher
    from core.service import client
    from core.ui import clipboard
    real = config.APP_DIR.parent
    marks = {k: (v if k == "neuevisor" else real / v.relative_to(config.WORKSPACE_ROOT)) for k, v in config.APP_MARKS.items()}

    def save_path(name):
        STUBS["saved"].append(name)
        return str(EXPORT_FILE)

    def launch_backend():
        return lambda app_id: STUBS["launched"].append(app_id) or {"ok": True, "focused": False}

    stack = [mock.patch.object(client, "_call", fake_service),
             mock.patch.dict(config.APP_MARKS, marks),
             mock.patch.object(launcher, "_launch_backend", launch_backend),
             mock.patch.object(clipboard, "copy_text", lambda text: STUBS["copied"].append(text) or True),
             mock.patch.object(runtime, "toggle_fullscreen", lambda: STUBS["fullscreen"].append(1) or True),
             mock.patch.object(runtime, "pick_save_path", save_path)]
    from contextlib import ExitStack
    ctx = ExitStack()
    for patch in stack:
        ctx.enter_context(patch)
    view_stubs(ctx)
    settings_stubs(ctx)
    return ctx


def main() -> int:
    import webview
    doc = bootstrap.WORKSPACE / SMOKE_PATH
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(SMOKE_DOC, encoding="utf-8")
    (bootstrap.WORKSPACE / LINKER_PATH).write_text(LINKER_DOC, encoding="utf-8")
    (bootstrap.WORKSPACE / REFERENCE_PATH).write_text(REFERENCE_DOC, encoding="utf-8")
    many = bootstrap.WORKSPACE / MANY_FOLDER
    many.mkdir(exist_ok=True)
    for n in range(9):
        (many / f"entry-{n}.md").write_text(f"# Entry {n}\n\nA short document {n}.\n", encoding="utf-8")
    catalog.rebuild_index()
    window = webview.create_window("Neuevisor smoke", html=shell_build.build_html(), js_api=NeuevisorAPI(), width=1280, height=860)
    print("ui smoke", flush=True)
    with stubbed_world():
        webview.start(run_checks, window, debug=False)
    failed = [r for r in results if not r[1]]
    print(f"{len(results)} checks, {len(failed)} failed, config data dir {config.DATA_DIR.name}")
    return 1 if failed or not finished.is_set() or not results else 0


if __name__ == "__main__":
    sys.exit(main())
