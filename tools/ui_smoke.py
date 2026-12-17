"""UI smoke run: opens the real window over a fixture tree and checks the shell through evaluate_js.

Usage: python tools/ui_smoke.py   (exit 0 when every check passes)
"""
import json
import sys
import threading
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from tests.support import bootstrap  # noqa: E402  (builds the fixture tree and points config at it)

import config  # noqa: E402
import shell_build  # noqa: E402
from bridge.api import NeuevisorAPI  # noqa: E402
from core.docs import catalog  # noqa: E402

SMOKE_PATH = "work/to-do/smoke-diagram.md"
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
LINKER_PATH = "work/to-do/smoke-linker.md"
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
results: list[tuple[str, bool, str]] = []
finished = threading.Event()


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{' - ' + detail if detail and not ok else ''}", flush=True)


class Page:
    """Small synchronous wrapper over window.evaluate_js."""

    def __init__(self, window):
        self.window = window

    def js(self, expr: str):
        return self.window.evaluate_js(expr)

    def wait(self, expr: str, timeout: float = 15.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(expr):
                    return True
            except Exception:  # noqa: BLE001 - the page may still be loading
                pass
            time.sleep(0.2)
        return False

    def key(self, key: str, ctrl: bool = False) -> None:
        self.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:%s,ctrlKey:%s,bubbles:true}));" % (json.dumps(key), json.dumps(ctrl)))
        time.sleep(0.25)


def check_launch(page: Page) -> None:
    ready = page.wait("document.documentElement.getAttribute('data-ready') === '1' && S.docs.length > 0", 40)
    record("launch: shell ready with the catalog loaded", ready)
    record("launch: empty reader shows the wordmark", page.js("!!document.querySelector('.reader-empty svg.brand-wordmark')"))
    record("launch: no command bar hint", not page.js("document.body.innerText.indexOf('Ctrl+K') >= 0"))
    page.js("window.__csp = []; document.addEventListener('securitypolicyviolation', function (e) { window.__csp.push(e.violatedDirective + ' ' + e.blockedURI); });")


def check_browse(page: Page) -> None:
    page.key("z")
    record("browse: z opens the overlay", page.js("!document.getElementById('browse-overlay').hidden"))
    rows = page.js("document.querySelectorAll('#browse-scroll .row').length")
    record("browse: rows capped at twelve", 0 < rows <= 12, str(rows))
    record("browse: more line shown past the cap", page.js("!!document.querySelector('.browse-more')"))
    record("browse: seven filter chips", page.js("document.querySelectorAll('#chip-row [data-filter]').length") == 7)
    before = page.js("document.getElementById('browse-count').textContent")
    page.js("document.querySelector('[data-filter=type]').click()")
    time.sleep(0.3)
    record("browse: filter menu opens", page.js("!document.getElementById('menu').hidden"))
    page.js("document.querySelector('#menu .menu-item').click()")
    time.sleep(0.3)
    after = page.js("document.getElementById('browse-count').textContent")
    record("browse: filter narrows the list", after != before, f"{before} -> {after}")
    record("browse: chip shows the selection", page.js("!!document.querySelector('[data-filter=type].status-chip-selected')"))
    page.js("document.getElementById('clear-btn').click()")
    time.sleep(0.2)
    record("browse: clear restores the list", page.js("document.getElementById('browse-count').textContent") == before)
    page.key("ArrowDown")
    record("browse: arrow moves the cursor", page.js("S.cursor") == 1)
    page.js("document.querySelector('[data-filter=type]').click()")
    time.sleep(0.2)
    page.js("document.querySelector('#menu .menu-item').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
    time.sleep(0.3)
    record("browse: Enter on a filter item does not open a doc", page.js("!S.doc && !document.getElementById('browse-overlay').hidden"))
    page.key("Escape")
    page.key("Escape")
    record("browse: Esc closes", page.js("document.getElementById('browse-overlay').hidden"))


def check_enter_open(page: Page) -> None:
    page.key("z")
    page.js("S.filters = {}; renderBrowse(); setCursor(S.vis.indexOf(%s), false)" % json.dumps(LINKER_PATH))
    page.key("Enter")
    record("browse: Enter opens the doc under the cursor", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(LINKER_PATH), 20))
    record("browse: opening a doc closes the overlay", page.js("document.getElementById('browse-overlay').hidden"))
    page.js("closeDoc()")


def check_document(page: Page) -> None:
    page.js("openDoc(%s)" % json.dumps(SMOKE_PATH))
    record("doc: opens", page.wait("!!S.doc && S.doc.path === %s" % json.dumps(SMOKE_PATH), 20))
    record("doc: title", page.js("document.querySelector('.doc-title').textContent") == "Smoke diagram")
    record("doc: chip strip", page.js("document.querySelectorAll('.doc-chips .status-chip').length") >= 4)
    record("doc: status glyph tile", page.js("!!document.querySelector('.doc-chips .doc-status .glyph-tile.glyph-state-running')"))
    record("doc: drift and freshness readout", page.js("document.querySelectorAll('.doc-readout .readout-item').length") == 3)
    record("doc: task list icons", page.js("document.querySelectorAll('.doc-body .task svg.ic').length") == 2)
    record("doc: admonition icon", page.js("!!document.querySelector('.admonition-icon svg.ic')"))
    record("doc: mermaid renders", page.wait("!!document.querySelector('pre.mermaid[data-rendered] svg')", 60))
    record("doc: script and handler do not run", page.js("typeof window.__pwned") == "undefined")
    record("doc: no script element in the body", page.js("document.querySelectorAll('.doc-body script').length") == 0)
    record("doc: links stay in the app", page.js("!!document.querySelector('.doc-body a[data-doc]')"))
    record("doc: citation links to Sources", page.js("(function(){var a=document.querySelector('.doc-body a.citation');return !!a&&!!document.getElementById(a.getAttribute('href').slice(1));})()"))
    record("doc: script text is shown, not run", page.js("document.querySelector('.doc-body').textContent.indexOf('__pwned') >= 0"))
    record("doc: backlinks block", page.js("!!document.querySelector('.doc-foot .foot-row[data-open]')"))
    record("doc: no csp violations so far", page.js("window.__csp.length") == 0, str(page.js("window.__csp")))


def check_view_keys(page: Page) -> None:
    page.key("m")
    record("outline: m shows it", page.js("document.getElementById('surface').dataset.outline") == "on"
           and page.js("getComputedStyle(document.querySelector('.outline')).display") != "none")
    record("outline: an active section", page.js("!!document.querySelector('.outline-item.is-active')"))
    page.js("document.querySelectorAll('.outline-item')[1].click()")
    time.sleep(0.3)
    record("outline: item scrolls to its section", page.js("document.getElementById('surface').scrollTop") > 0)
    page.key("m")
    record("outline: m hides it", page.js("document.getElementById('surface').dataset.outline") == "off")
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
    page.key("F4", ctrl=True)
    record("close: Ctrl+F4 closes the doc", page.js("!S.doc && !!document.querySelector('.reader-empty')"))
    page.key("z")
    page.key("Escape")
    record("close: Esc leaves the empty reader", page.js("document.getElementById('browse-overlay').hidden"))
    record("csp: no violations in the run", page.js("window.__csp.length") == 0, str(page.js("window.__csp")))


def run_checks(window) -> None:
    page = Page(window)
    try:
        for step in (check_launch, check_browse, check_enter_open, check_document, check_view_keys, check_close):
            step(page)
    except Exception as exc:  # noqa: BLE001 - report any harness failure as a failed check
        record("harness", False, repr(exc))
    finally:
        finished.set()
        window.destroy()


def main() -> int:
    import webview
    doc = bootstrap.WORKSPACE / SMOKE_PATH
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(SMOKE_DOC, encoding="utf-8")
    (bootstrap.WORKSPACE / LINKER_PATH).write_text(LINKER_DOC, encoding="utf-8")
    catalog.rebuild_index()
    window = webview.create_window("Neuevisor smoke", html=shell_build.build_html(), js_api=NeuevisorAPI(), width=1280, height=860)
    print("ui smoke", flush=True)
    webview.start(run_checks, window, debug=False)
    failed = [r for r in results if not r[1]]
    print(f"{len(results)} checks, {len(failed)} failed, config data dir {config.DATA_DIR.name}")
    return 1 if failed or not finished.is_set() or not results else 0


if __name__ == "__main__":
    sys.exit(main())
