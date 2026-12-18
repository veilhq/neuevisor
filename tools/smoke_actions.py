"""UI smoke steps for the write side: editor, writeback, create, organize, scratch and drop import."""
import json
import time

from smoke_bar import FAKE, bar_key, type_into_bar
from smoke_support import Page, record
from tests.support import bootstrap

from core.docs import catalog

DOC = """# Actions doc

Intro.

- Created: 2026-12-10 09:00
- Updated: 2026-12-16 09:00
- Tags: smoke
- Kind: Spike
- Type: Professional
- Status: Planned
- Project: Portal
- Horizon: Sprint

---

## Notes

Body text for the editor.

## Tasks

- [ ] First task
- [ ] Second task
"""
LINKS = "# Actions linker\n\nSee [the doc](smoke-actions.md).\n\n- Created: 2026-12-10 09:00\n- Updated: 2026-12-16 09:00\n- Tags: smoke\n- Kind: Spike\n- Type: Professional\n- Status: Planned\n- Project: Portal\n- Horizon: Sprint\n"
ACT = "work/to-do/smoke-actions.md"
LINKER = "work/to-do/smoke-actions-linker.md"


def disk(rel: str) -> str:
    return (bootstrap.WORKSPACE / rel).read_text(encoding="utf-8")


def put(rel: str, text: str) -> None:
    full = bootstrap.WORKSPACE / rel
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(text, encoding="utf-8")
    catalog.refresh_single(rel)


def reload_catalog(page: Page) -> None:
    page.js("loadCatalog()")
    time.sleep(0.5)


def toasts(page: Page) -> list:
    return page.js("window.__toasts") or []


def open_doc(page: Page, rel: str) -> bool:
    page.js("openDoc(%s)" % json.dumps(rel))
    return page.wait("S.path === %s && !!S.doc && !S.edit" % json.dumps(rel), 15)


def type_in_editor(page: Page, text: str) -> None:
    page.js("(function(){var t=document.getElementById('editor');t.value=%s;t.dispatchEvent(new Event('input',{bubbles:true}));})()" % json.dumps(text))
    time.sleep(0.2)


def dialog_button(page: Page, label: str) -> None:
    page.js("Array.prototype.filter.call(document.querySelectorAll('#dlg-panel [data-dlg]'),function(b){return b.textContent===%s;})[0].click()" % json.dumps(label))
    time.sleep(0.4)


def run_bar(page: Page, query: str) -> None:
    page.key("k", ctrl=True)
    type_into_bar(page, ">" + query)
    bar_key(page, "Enter")


def check_setup(page: Page) -> None:
    FAKE["reindex_delay"] = 0
    put(ACT, DOC)
    put(LINKER, LINKS)
    reload_catalog(page)
    page.js("window.__toasts=[];var n=notify;notify=function(m,v){window.__toasts.push(v+':'+m);n(m,v);}")
    record("actions: writes go to the temp fixture tree", "hyperspace" not in str(bootstrap.WORKSPACE).replace(str(bootstrap.TMP), ""))


def check_editor(page: Page) -> None:
    record("editor: the doc opens", open_doc(page, ACT))
    page.key("e")
    record("editor: e switches to an editable view", page.wait("!!S.edit && !!document.getElementById('editor')", 10))
    record("editor: the editor spans the surface width",
           page.js("document.getElementById('editor').offsetWidth > document.getElementById('surface').clientWidth * 0.6"))
    page.js("(function(){var t=document.getElementById('editor');t.focus();t.setSelectionRange(0,0);})()")
    page.js("document.getElementById('editor').dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true}))")
    record("editor: Tab indents", page.js("document.getElementById('editor').value.indexOf('  # Actions doc') === 0"))
    type_in_editor(page, DOC.replace("Body text for the editor.", "Body text EDITED by smoke."))
    record("editor: typing marks the state unsaved", page.js("document.getElementById('editor-state').textContent.indexOf('Unsaved') >= 0"))
    page.key("Escape")
    record("editor: Esc with changes asks first", page.wait("dialogOpen() && !!S.edit", 5))
    dialog_button(page, "Keep editing")
    record("editor: keep editing stays in the editor", page.js("!!S.edit && !dialogOpen()"))
    put(ACT, DOC + "\nOn disk change.\n")
    page.key("s", ctrl=True)
    record("editor: a changed file raises the conflict prompt", page.wait("dialogOpen() && document.querySelector('#dlg-panel').textContent.indexOf('changed on disk') >= 0", 8))
    dialog_button(page, "Overwrite")
    record("editor: overwrite saves the typed text", page.wait("S.edit && !editDirty()", 8) and "EDITED by smoke" in disk(ACT))
    page.key("Escape")
    record("editor: Esc leaves and the doc shows the change", page.wait("!S.edit && document.querySelector('.doc-body').textContent.indexOf('EDITED by smoke') >= 0", 10),
           str(page.js("[!!S.edit, dialogOpen(), (document.querySelector('.doc-body')||{textContent:'none'}).textContent.slice(0,120)]")))
    page.key("e")
    page.wait("!!S.edit", 8)
    type_in_editor(page, disk(ACT).replace("EDITED", "RELOADED") + "\nlost\n")
    put(ACT, disk(ACT) + "\nSecond disk change.\n")
    page.key("s", ctrl=True)
    page.wait("dialogOpen()", 8)
    dialog_button(page, "Reload")
    record("editor: reload takes the disk text", page.wait("S.edit && S.edit.text.indexOf('Second disk change') >= 0 && !editDirty()", 8))
    page.key("Escape")
    record("editor: the interrupted write left no temp file", not list((bootstrap.WORKSPACE / "work/to-do").glob("*.tmp")))


def check_writeback(page: Page) -> None:
    open_doc(page, LINKER)
    put(ACT, DOC)
    open_doc(page, ACT)
    record("writeback: task boxes render as icons", page.js("!document.querySelector('.doc-body .task-box') && document.querySelectorAll('.doc-body li.task > svg.ic').length === 2"),
           str(page.js("(document.querySelector('.doc-body li.task')||{outerHTML:'none'}).outerHTML.slice(0,200)")))
    page.js("document.querySelectorAll('.doc-body li.task')[0].click()")
    record("writeback: a checkbox click updates the file", page.wait("S.doc && document.querySelectorAll('.doc-body li.task-done').length === 1", 8) and "- [x] First task" in disk(ACT))
    open_doc(page, LINKER)
    open_doc(page, ACT)
    record("writeback: the checked task persists after reload", page.js("document.querySelectorAll('.doc-body li.task-done').length") == 1)
    put(ACT, "Outside edit\n\n" + disk(ACT))
    page.js("window.__toasts=[]")
    page.js("document.querySelectorAll('.doc-body li.task')[1].click()")
    page.wait("window.__toasts.length > 0", 6)
    record("writeback: a click on a stale view is a conflict and writes nothing", any(t.startswith("warn:") for t in toasts(page)) and disk(ACT).startswith("Outside edit"))
    open_doc(page, LINKER)
    open_doc(page, ACT)
    page.js("window.__toasts=[]")
    before = disk(ACT)
    page.js("applyStatus(%s,'Nonsense')" % json.dumps(ACT))
    page.wait("window.__toasts.length > 0", 6)
    record("status: a disallowed transition shows an error toast", any(t.startswith("error:") for t in toasts(page)))
    record("status: and changes nothing", disk(ACT) == before)
    page.js("applyStatus(%s,'In Progress')" % json.dumps(ACT))
    record("status: an allowed change updates the metadata", page.wait("true", 1) and page.wait("S.doc && JSON.stringify(S.doc).indexOf('In Progress') >= 0", 10) and "- Status: In Progress" in disk(ACT))
    run_bar(page, "set status")
    record("status: the command bar opens the status prompt", page.wait("dialogOpen() && document.querySelectorAll('#dlg-panel [data-dlg-choice]').length > 1", 8))
    page.key("Escape")


def check_create(page: Page) -> None:
    for kind, title, slug in (("new work item", "Smoke created work", "smoke-created-work"), ("new idea", "Smoke created idea", "smoke-created-idea"), ("new research doc", "Smoke created research", "smoke-created-research")):
        run_bar(page, kind)
        record("create: %s asks for a title" % kind, page.wait("dialogOpen() && !!document.getElementById('dlg-input')", 8))
        page.js("document.getElementById('dlg-input').value=%s" % json.dumps(title))
        dialog_button(page, "Create")
        record("create: %s opens the new doc" % kind, page.wait("!!S.doc && S.path.indexOf(%s) >= 0 && !!S.byPath[S.path]" % json.dumps(slug), 15), str(page.js("[S.path, window.__toasts]")))


def check_organize(page: Page) -> None:
    put(ACT, DOC)
    reload_catalog(page)
    open_doc(page, LINKER)
    page.js("openDir('work/to-do')")
    page.wait("S.dirPath === 'work/to-do'", 10)
    record("organize: directory rows carry hover actions", page.js("document.querySelectorAll('.dir-item').length > 0 && document.querySelectorAll('.dir-row .row-actions [data-row-act]').length >= 3"))
    page.js("document.querySelector('.dir-item').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:40,clientY:40}))")
    labels = page.js("Array.prototype.map.call(document.querySelectorAll('#menu .menu-item-label'),function(n){return n.textContent;})") or []
    record("organize: right-click on a row shows the menu", all(any(w in l for l in labels) for w in ("status", "ags", "done", "elete")), str(labels))
    page.key("Escape")
    open_doc(page, ACT)
    page.js("document.querySelector('.doc-main').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:200,clientY:200}))")
    record("organize: right-click on the open doc shows the menu", page.js("document.querySelectorAll('#menu .menu-item').length") >= 4)
    page.key("Escape")
    page.js("moveDoneFor(%s)" % json.dumps(ACT))
    record("organize: move to done relocates the doc", page.wait("S.path === 'work/done/smoke-actions.md'", 15) and not (bootstrap.WORKSPACE / ACT).exists())
    record("organize: links to it still resolve", "work/done/smoke-actions.md" in page.js("JSON.stringify(S.docs.map(function(d){return d.path;}))") and "smoke-actions.md" in disk(LINKER))
    done = "work/done/smoke-actions.md"
    page.js("deleteFor(%s)" % json.dumps(done))
    record("organize: delete asks to confirm", page.wait("dialogOpen()", 6) and (bootstrap.WORKSPACE / done).exists())
    dialog_button(page, "Delete")
    page.wait("!S.byPath[%s]" % json.dumps(done), 10)
    record("organize: delete removes the file and the catalog entry", not (bootstrap.WORKSPACE / done).exists() and page.js("!S.byPath[%s]" % json.dumps(done)))


def check_scratch(page: Page) -> None:
    page.js("closeDoc()")
    page.key("`")
    record("scratch: backtick opens the journal in the editor", page.wait("!!S.edit && S.path.indexOf('.scratch/') === 0", 15))
    record("scratch: the entry is time-stamped", page.js("/\\n## \\d\\d:\\d\\d\\n/.test(document.getElementById('editor').value)"))
    path = page.js("S.path")
    type_in_editor(page, page.js("document.getElementById('editor').value") + "Smoke scratch marker zebra.\n")
    page.key("s", ctrl=True)
    page.wait("S.edit && !editDirty()", 8)
    record("scratch: saving writes the note", "zebra" in disk(path))
    page.key("Escape")
    page.wait("!S.edit", 6)
    record("scratch: it is in the catalog for search", page.js("!!S.byPath[%s]" % json.dumps(path)))
    page.js("closeDoc()")
    run_bar(page, "scratch")
    record("scratch: the command bar entry opens it too", page.wait("S.path === %s && !!S.edit" % json.dumps(path), 15))
    page.key("Escape")
    page.wait("dialogOpen()", 4)
    dialog_button(page, "Discard")
    page.js("closeDoc()")


def drop(page: Page, name: str) -> None:
    page.js("(function(){var dt=new DataTransfer();dt.items.add(new File(['# Dropped doc\\n\\nBody.\\n'],%s,{type:'text/plain'}));"
            "var ev=new Event('drop',{bubbles:true,cancelable:true});ev.dataTransfer=dt;window.dispatchEvent(ev);})()" % json.dumps(name))


def check_drop(page: Page) -> None:
    page.js("(function(){var dt=new DataTransfer();dt.items.add(new File(['x'],'a.md'));"
            "var ev=new Event('dragenter',{bubbles:true});ev.dataTransfer=dt;window.dispatchEvent(ev);})()")
    record("drop: dragging a file covers the window with the drop zone", page.wait(
        "(function(){var o=document.getElementById('drop-overlay'),z=o.querySelector('.drop-zone'),r=z.getBoundingClientRect();"
        "return !o.hidden && r.width > innerWidth * 0.9 && r.height > innerHeight * 0.85 && getComputedStyle(o).backdropFilter.indexOf('blur') >= 0;})()", 5))
    drop(page, "dropped-note.md")
    record("drop: dropping clears the drop zone", page.wait("document.getElementById('drop-overlay').hidden", 5))
    record("drop: a .md asks for a destination defaulting to .external", page.wait("dialogOpen() && document.getElementById('dlg-input') && document.getElementById('dlg-input').value === '.external'", 8))
    dialog_button(page, "Import")
    record("drop: the imported doc opens", page.wait("S.path === '.external/dropped-note.md'", 15) and (bootstrap.WORKSPACE / ".external/dropped-note.md").exists(), str(page.js("[S.path, window.__toasts]")))
    page.js("window.__toasts=[]")
    before = sorted(p.name for p in (bootstrap.WORKSPACE / ".external").iterdir())
    drop(page, "image.png")
    page.wait("window.__toasts.length > 0", 6)
    record("drop: another type shows an error toast", any(t.startswith("error:") for t in toasts(page)))
    record("drop: and imports nothing", sorted(p.name for p in (bootstrap.WORKSPACE / ".external").iterdir()) == before and not page.js("dialogOpen()"))
    page.js("closeDoc()")
