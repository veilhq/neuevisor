"""Settings view checks for the UI smoke run: the MCP service is a stub, so nothing here can reach a real one."""
import json
import os
import time
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import config
from core.apps import mcp
from core.ui import screensaver
from smoke_bar import bar_key, type_into_bar
from smoke_support import Page, record

MCP = {"running": False, "pid": None, "fail": False, "calls": []}
SIX = ["Glyph Chase", "Grid", "Glyph Dither", "Rorschach", "GL Particles", "GL Dither"]


def fake_status():
    return {"ok": True, "running": MCP["running"], "pid": MCP["pid"], "port": config.INDEX_SERVICE_PORT, "port_open": MCP["running"],
            "owned": False, "available": True}


def fake_call(name):
    def call(*args, **kwargs):
        MCP["calls"].append(name)
        if MCP["fail"]:
            return {"ok": False, "error": "port in use by an unknown process"}
        MCP["running"] = name != "stop"
        MCP["pid"] = 4242 if MCP["running"] else None
        return {"ok": True, "pid": 4242, "action": name}
    return call


def settings_stubs(ctx: ExitStack) -> None:
    """The MCP core module replaced for the run, and the idle start switched off so the saver only runs on purpose."""
    ctx.enter_context(mock.patch.object(mcp, "status", fake_status))
    for name in ("start", "stop", "restart"):
        ctx.enter_context(mock.patch.object(mcp, name, fake_call(name)))
    screensaver.save({"idle": 0})


def open_settings(page: Page) -> None:
    page.key(",")
    page.wait("!!S.view && S.view.id === 'settings' && !!document.querySelector('#set-mcp .settings-row')", 5)


def click(page: Page, selector: str) -> None:
    page.js("document.querySelector(%s).click()" % json.dumps(selector))
    time.sleep(0.4)


def tab(page: Page, name: str) -> None:
    click(page, "[data-testid=settings-tab-%s]" % name)


def check_tabs(page: Page) -> None:
    shown = "Array.prototype.filter.call(document.querySelectorAll('.view-settings .settings-tab-panel'), function(p){return !p.hidden;}).map(function(p){return p.id;})"
    record("settings: four tabs on the folder rail, one panel showing",
           page.js("document.querySelectorAll('#settings-tabs[role=tablist] .nav-tab-folder[role=tab]').length") == 4 and len(page.js(shown)) == 1)
    tab(page, "maps")
    record("settings: a tab click shows its panel and marks the tab", page.js(shown) == ["settings-tab-maps"]
           and page.js("document.querySelector('[data-testid=settings-tab-maps]').getAttribute('aria-selected')") == "true")
    page.js("document.querySelector('[data-testid=settings-tab-maps]').focus()")
    page.js("document.querySelector('[data-testid=settings-tab-maps]').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))")
    record("settings: arrow keys move between tabs", page.wait("document.querySelector('[data-testid=settings-tab-saver]').getAttribute('aria-selected') === 'true'", 5), str(page.js(shown)))
    page.key(",")
    page.wait("!S.view", 5)
    page.key(",")
    page.wait("!!S.view && S.view.id === 'settings'", 5)
    record("settings: reopening keeps the last tab", page.js(shown) == ["settings-tab-saver"])


def check_settings_open(page: Page) -> None:
    record("settings: the service stub is not the real port", config.INDEX_SERVICE_PORT != 8738)
    page.key("k", ctrl=True)
    type_into_bar(page, ">")
    labels = page.js("CB.items.filter(function(i){return i.kind==='action';}).map(function(i){return i.title;})")
    page.key("Escape")
    record("settings: the command bar lists settings and the screensaver", "Open settings" in labels and "Start the screensaver" in labels, str(labels))
    page.key("k", ctrl=True)
    type_into_bar(page, "open settings")
    bar_key(page, "Enter")
    record("settings: the command bar opens it in the reader", page.wait("!!S.view && S.view.id === 'settings' && !!document.querySelector('#reader .view-settings .dir-surface')", 5))
    record("settings: the topbar names it", page.js("document.querySelector('#topbar .topbar-here').textContent") == "Settings")
    check_tabs(page)
    record("settings: no service was started by launching or opening the view", MCP["calls"] == [], str(MCP["calls"]))
    page.key("Escape")
    record("settings: Esc leaves it like a doc", page.wait("!S.view && !!document.querySelector('.reader-empty')", 5))
    page.key(",")
    record("settings: the comma key opens it", page.wait("!!S.view && S.view.id === 'settings'", 5))
    page.key(",")
    record("settings: the comma key again leaves it", page.wait("!S.view", 5))
    page.key("?")
    help_text = page.js("document.getElementById('help-grid').textContent")
    record("settings: the ? overlay lists settings and the screensaver", "Open settings" in help_text and "Start the screensaver" in help_text)
    page.key("Escape")


def state(page: Page) -> str:
    return page.js("document.querySelector('[data-testid=mcp-state]').className + '|' + document.querySelector('[data-testid=mcp-state]').textContent")


def check_mcp(page: Page) -> None:
    open_settings(page)
    tab(page, "service")
    record("mcp: stopped shows an icon and muted text", page.wait("document.querySelector('.mcp-state.mcp-muted svg.ic') && document.querySelector('.mcp-state').textContent === 'Stopped'", 5), state(page))
    record("mcp: Stop is off while stopped", page.js("document.querySelector('[data-mcp=stop]').disabled && !document.querySelector('[data-mcp=start]').disabled"))
    record("mcp: opening the view only read the status", MCP["calls"] == [])
    click(page, "[data-mcp=start]")
    record("mcp: Start calls the service once", MCP["calls"] == ["start"], str(MCP["calls"]))
    record("mcp: running shows the PID in green text with an icon", page.wait("!!document.querySelector('.mcp-state.mcp-ok svg.ic') && document.querySelector('.mcp-state').textContent === 'Running - PID 4242'", 5), state(page))
    record("mcp: Start is off while running", page.js("document.querySelector('[data-mcp=start]').disabled && !document.querySelector('[data-mcp=stop]').disabled"))
    click(page, "[data-mcp=restart]")
    record("mcp: Restart calls the service", MCP["calls"] == ["start", "restart"], str(MCP["calls"]))
    page.js("window.__toasts=[];var n=notify;notify=function(m,v){window.__toasts.push(v+':'+m);n(m,v);}")
    MCP["fail"] = True
    click(page, "[data-mcp=restart]")
    record("mcp: a failure shows as a toast", page.wait("window.__toasts.length > 0 && window.__toasts[0].indexOf('error:') === 0", 5), str(page.js("window.__toasts")))
    MCP["fail"] = False
    click(page, "[data-mcp=stop]")
    record("mcp: Stop calls the service and the state follows", MCP["calls"][-1] == "stop" and page.wait("document.querySelector('.mcp-state').textContent === 'Stopped'", 5), str(MCP["calls"]))
    MCP["running"], MCP["pid"] = True, 777
    record("mcp: the view follows a change made elsewhere", page.wait("document.querySelector('.mcp-state').textContent === 'Running - PID 777'", 12), state(page))
    MCP["running"], MCP["pid"] = False, None


def check_theme(page: Page) -> None:
    tab(page, "theme")
    record("theme: it starts on the default Mono map", page.js("document.querySelector('[data-testid=theme-map-mono]').getAttribute('aria-pressed')") == "true")
    before = page.js("document.documentElement.style.getPropertyValue('--accent')")
    click(page, "[data-testid=theme-map-tundra]")
    page.js("window.__t = null; window.pywebview.api.theme_state().then(function(s){ window.__t = s; }); 0")
    record("theme: picking a gradient map saves the shared theme", page.wait("window.__t && window.__t.gradientMap === 'tundra'", 5)
           and json.loads(Path(os.environ["HYPERKIT_THEME_FILE"]).read_text(encoding="utf-8"))["gradientMap"] == "tundra")
    record("theme: the palette applies at once", page.js("window.__t.palette.gradientMap") == "tundra" and page.js("document.documentElement.style.getPropertyValue('--warm')") == page.js("window.__t.palette.warm") and page.js("document.querySelector('[data-testid=theme-map-tundra]').getAttribute('aria-pressed')") == "true")
    click(page, "[data-testid=theme-map-custom]")
    record("theme: Custom shows the accent and palette rows", page.wait("!!document.querySelector('[data-testid=theme-accent]') && !!document.querySelector('[data-testid=theme-palette-triadic]')", 5))
    page.js("var i=document.querySelector('[data-testid=theme-accent]'); i.value='#ff00aa'; i.dispatchEvent(new Event('change'))")
    record("theme: a custom accent applies", page.wait("document.documentElement.style.getPropertyValue('--accent') === '#ff00aa'", 5), str(page.js("document.documentElement.style.getPropertyValue('--accent')")))
    click(page, "[data-testid=theme-palette-triadic]")
    record("theme: a palette mode is kept", page.wait("document.querySelector('[data-testid=theme-palette-triadic]').getAttribute('aria-pressed') === 'true'", 5))
    click(page, "[data-testid=theme-light]")
    record("theme: the light switch applies the light palette", page.wait("document.documentElement.classList.contains('a11y-bw-theme') && document.querySelector('[data-testid=theme-light]').getAttribute('aria-checked') === 'true'", 5))
    click(page, "[data-testid=theme-light]")
    record("theme: and back to dark", page.wait("!document.documentElement.classList.contains('a11y-bw-theme')", 5))
    click(page, "[data-testid=theme-map-mono]")
    record("theme: back on Mono the accent is restored", page.wait("document.querySelector('[data-testid=theme-map-mono]').getAttribute('aria-pressed') === 'true'", 5)
           and page.js("document.documentElement.style.getPropertyValue('--accent')") == before)
    check_user_maps(page)


def check_user_maps(page: Page) -> None:
    tab(page, "maps")
    record("maps: with no saved maps the tab says so and the editor asks for a pick",
           page.js("!!document.querySelector('#set-maps .view-note') && !!document.querySelector('#set-map-edit .view-note')"))
    click(page, "[data-testid=theme-map-new]")
    page.js("document.getElementById('dlg-input').value = 'Night'")
    click(page, "#dlg-panel .action-button-primary")
    record("maps: Save as map adds the map and switches to it", page.wait("!!document.querySelector('[data-testid=theme-user-user-night][aria-pressed=true]') && !!document.querySelector('[data-testid=theme-swatch-accent]')", 5))
    record("maps: the tiles fit the tab and mark the one in force",
           page.js("var l=document.querySelector('.theme-maps'); l.clientWidth > 0 && l.scrollWidth <= l.clientWidth && l.querySelector('.theme-map-swatches').children.length === 4 && document.querySelectorAll('.theme-map-mark').length === 1 && !!document.querySelector('[aria-pressed=true] > .theme-map-mark')"))
    record("maps: the Theme tab names the map in force",
           "Night" in page.js("document.querySelector('#set-theme .settings-row').textContent"))
    record("maps: the built-in picker shows no thumb while a user map is on",
           page.js("getComputedStyle(document.querySelector('[data-testid=theme-map-mono]').parentNode, '::before').visibility") == "hidden")
    page.js("var i=document.querySelector('[data-testid=theme-swatch-accent]'); i.value='#abcdef'; i.dispatchEvent(new Event('change'))")
    record("maps: editing a swatch applies and saves", page.wait("document.documentElement.style.getPropertyValue('--accent') === '#abcdef'", 5)
           and json.loads(Path(os.environ["HYPERKIT_THEME_FILE"]).read_text(encoding="utf-8"))["userGradientMaps"]["user-night"]["accent"] == "#abcdef")
    page.js("var i=document.querySelector('[data-testid=theme-state-error]'); i.value='#ff00ff'; i.dispatchEvent(new Event('change'))")
    record("maps: a state color applies", page.wait("document.documentElement.style.getPropertyValue('--error') === '#ff00ff'", 5))
    click(page, "[data-testid=theme-ramp]")
    record("maps: the ramp switch adds five stops", page.wait("document.querySelectorAll('[data-testid^=theme-ramp-]').length === 5 && !!document.documentElement.style.getPropertyValue('--ramp-0')", 5))
    click(page, "[data-testid=theme-map-delete]")
    click(page, "#dlg-panel .action-button-danger")
    record("maps: deleting the map in force moves to Mono", page.wait("document.querySelector('[data-testid=theme-map-mono]').getAttribute('aria-pressed') === 'true' && !document.querySelector('[data-testid^=theme-user-]')", 5))


def pick(page: Page, selector: str, value: str) -> None:
    page.js("var s=document.querySelector(%s); s.value=%s; s.dispatchEvent(new Event('change'))" % (json.dumps(selector), json.dumps(value)))
    time.sleep(0.4)


def check_saver_looks(page: Page) -> None:
    record("saver: every mode card draws a preview", page.wait("document.querySelectorAll('.ss-mode canvas').length === 6 && Array.prototype.every.call(document.querySelectorAll('.ss-mode canvas'), function(c){return c.width > 1;})", 10))
    record("saver: the stage previews the selected mode", page.js("document.querySelector('[data-testid=ss-stage-name]').textContent") == "Grid" and page.js("document.querySelector('.ss-frame-stage canvas').width") > 1)
    click(page, "[data-testid=ss-grid-mouse]")
    record("saver: Grid shows its mouse switch, and it is saved", page.js("__gridMouse.get()") is False and screensaver.get()["gridMouse"] is False)
    click(page, "[data-testid=ss-mode-gl-dither]")
    record("saver: a dither mode swaps in the pattern picker", page.js("!document.querySelector('[data-testid=ss-grid-mouse]') && document.querySelectorAll('[data-testid=ss-pattern] option').length > 1"))
    pick(page, "[data-testid=ss-pattern]", "worley")
    record("saver: the pattern applies and is saved", page.js("__screensaver.getDitherPattern()") == "worley" and screensaver.get()["ditherPattern"] == "worley")
    click(page, "[data-testid=ss-mode-glyph-chase]")
    click(page, "[data-testid=ss-hue-blue]")
    click(page, "[data-testid=ss-base-grey]")
    click(page, "[data-testid=ss-mirror]")
    got = screensaver.get()
    record("saver: Glyph Chase color, base and mirror apply and are saved",
           page.js("[__screensaver.getChaseHue(), __screensaver.getChaseBase(), __screensaver.getChaseMirror()]") == ["blue", "grey", True]
           and (got["chaseHue"], got["chaseBase"], got["chaseMirror"]) == ("blue", "grey", True), str(got))
    record("saver: the segmented picks show as pressed", page.js("document.querySelector('[data-testid=ss-hue-blue]').getAttribute('aria-pressed') + document.querySelector('[data-testid=ss-mirror]').getAttribute('aria-checked')") == "truetrue")
    faces = page.js("Array.prototype.map.call(document.querySelectorAll('[data-testid=ss-clock] option'), function(o){return o.value;})")
    record("saver: the clock picker lists None and the six faces", faces == ["none", "digital-24", "digital-12", "word-clock", "lcd", "flip", "dot-matrix"], str(faces))
    pick(page, "[data-testid=ss-clock]", "flip")
    record("saver: the clock face applies and is saved", page.js("__screensaver.getClockFace()") == "flip" and screensaver.get()["clockFace"] == "flip")
    click(page, "[data-testid=ss-palette]")
    record("saver: the full palette switch applies and is saved", page.js("__screensaver.getUsePalette()") is True and screensaver.get()["palette"] is True)
    page.js("ssRestoring = true; __screensaver.setChaseHue('red'); __screensaver.setUsePalette(false); ssRestoring = false; window.__r = 0; ssRestore().then(function(){ window.__r = 1; }); 0")
    record("saver: a restart restores the saved looks", page.wait("window.__r === 1", 5) and page.js("__screensaver.getChaseHue() + '|' + __screensaver.getUsePalette()") == "blue|true")
    click(page, "[data-testid=ss-palette]")
    pick(page, "[data-testid=ss-clock]", "digital-24")
    click(page, "[data-testid=ss-mode-grid]")


def check_saver(page: Page) -> None:
    tab(page, "saver")
    names = page.js("Array.prototype.map.call(document.querySelectorAll('.ss-mode-name'), function(n){return n.textContent;})")
    record("saver: exactly the six modes are listed", names == SIX, str(names))
    record("saver: the engine registry holds only those six", sorted(page.js("Object.keys(window.ssModes)")) == sorted(["glyph-chase", "grid", "glyph-dither", "rorschach", "gl-particles", "gl-dither"]))
    click(page, "[data-testid=ss-mode-grid]")
    record("saver: picking a mode selects it", page.js("__screensaver.getMode()") == "grid" and page.js("document.querySelector('[data-testid=ss-mode-grid]').getAttribute('aria-pressed')") == "true")
    record("saver: the mode is saved through the bridge", screensaver.get()["mode"] == "grid", str(screensaver.get()))
    click(page, "[data-testid=ss-idle-60000]")
    record("saver: the idle time is applied and saved", page.js("__screensaver.getIdleTimeout()") == 60000 and screensaver.get()["idle"] == 60000)
    click(page, "[data-testid=ss-idle-0]")
    record("saver: Off disables the idle start", page.js("__screensaver.getIdleTimeout()") == 0 and screensaver.get()["idle"] == 0)
    record("saver: the idle choices include 2 and 15 minutes", page.js("!!document.querySelector('[data-testid=ss-idle-120000]') && !!document.querySelector('[data-testid=ss-idle-900000]')"))
    check_saver_looks(page)
    click(page, "[data-testid=ss-start]")
    record("saver: Start now shows the overlay", page.wait("__screensaver.isActive() && document.querySelector('.screensaver-overlay').classList.contains('active')", 5), str(page.js("document.querySelector('.screensaver-overlay').className")))
    page.js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'a',bubbles:true}))")
    record("saver: any key clears it", page.wait("!__screensaver.isActive()", 5))
    click(page, "[data-testid=ss-start]")
    page.wait("__screensaver.isActive()", 5)
    page.js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
    record("saver: Esc clears it and leaves the view open", page.wait("!__screensaver.isActive()", 5) and page.js("!!S.view && S.view.id === 'settings'"))
    click(page, "[data-testid=ss-mode-glyph-chase]")
    page.key(",")
    page.wait("!S.view", 5)
    page.key("s")
    record("saver: the s key starts it", page.wait("__screensaver.isActive()", 5))
    page.js("window.dispatchEvent(new KeyboardEvent('keydown',{key:'a',bubbles:true}))")
    record("saver: and a key clears it again", page.wait("!__screensaver.isActive()", 5))
    record("saver: the idle start stayed off for the whole run", page.js("__screensaver.getIdleTimeout()") == 0)


def check_settings(page: Page) -> None:
    check_settings_open(page)
    check_mcp(page)
    check_theme(page)
    check_saver(page)
    page.key("Escape")
    page.wait("!S.view", 5)
