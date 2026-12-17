/* Editor mode: the reader swaps its body for the document source; saves are checked against the file on disk. */
var EDIT_TAB = '  ';

function editDirty() { return !!S.edit && S.edit.text !== S.edit.saved; }

function editorHtml() {
  return '<div class="editor"><div class="editor-bar"><span class="legend"><span class="kbd">Ctrl</span> <span class="kbd">S</span> save <span class="kbd">Tab</span> indent <span class="kbd">Esc</span> leave</span>' +
    '<span class="editor-state" id="editor-state"></span><button class="action-button action-button-primary" data-act="save">' + ic('check', 'ic-sm') + 'Save</button></div>' +
    '<textarea class="form-textarea editor-area" id="editor" spellcheck="false" aria-label="Document source">' + esc(S.edit.text) + '</textarea></div>';
}
function updateEditState() {
  var el = $('#editor-state');
  if (!el || !S.edit) return;
  var dirty = editDirty();
  el.className = 'editor-state' + (dirty ? ' is-dirty' : '');
  el.innerHTML = ic(dirty ? 'circle-dashed' : 'circle-check', 'ic-sm') + (dirty ? 'Unsaved changes' : 'Saved');
}
function focusEditor(toEnd) {
  var ed = $('#editor');
  if (!ed) return;
  ed.focus();
  if (toEnd) { ed.setSelectionRange(ed.value.length, ed.value.length); ed.scrollTop = ed.scrollHeight; }
}

/* Tab indents the selected lines (or inserts two spaces); Shift+Tab takes one level back off. */
function editorTab(e, ed) {
  e.preventDefault();
  var v = ed.value, a = ed.selectionStart, b = ed.selectionEnd;
  if (!e.shiftKey && v.slice(a, b).indexOf('\n') < 0) ed.setRangeText(EDIT_TAB, a, b, 'end');
  else {
    var start = v.lastIndexOf('\n', a - 1) + 1;
    var block = v.slice(start, b).split('\n').map(function (l) { return e.shiftKey ? l.replace(/^( {1,2}|\t)/, '') : EDIT_TAB + l; }).join('\n');
    ed.setRangeText(block, start, b, 'select');
  }
  S.edit.text = ed.value;
  updateEditState();
}
function bindEditor() {
  var ed = $('#editor');
  if (!ed) return;
  ed.addEventListener('input', function () { S.edit.text = ed.value; updateEditState(); });
  ed.addEventListener('keydown', function (e) { if (e.key === 'Tab' && !e.ctrlKey && !e.altKey) editorTab(e, ed); });
  updateEditState();
}

function startEdit(append) {
  if (!S.doc) { notify('Open a document to edit it', 'info'); return Promise.resolve(); }
  if (S.edit) { focusEditor(); return Promise.resolve(); }
  return bridge('read_for_edit', S.path).then(function (r) {
    if (!r || r.error) { notify('That document cannot be edited', 'error'); return; }
    S.edit = { path: r.path, text: r.text + (append || ''), saved: r.text, hash: r.hash };
    renderReader();
    focusEditor(!!append);
  });
}

function saveEdit(force) {
  var e = S.edit;
  if (!e) return Promise.resolve(false);
  var sent = e.text;
  return bridge('save_doc', e.path, sent, e.hash, !!force).then(function (res) {
    if (!res || res.error) { notify(res && res.error ? res.error : 'Save failed', 'error'); return false; }
    if (res.conflict) { conflictPrompt(); return false; }
    e.hash = res.hash; e.saved = sent;
    updateEditState();
    notify('Saved', 'success');
    refreshView(e.path);
    return true;
  });
}

function reloadEdit() {
  return bridge('read_for_edit', S.edit.path).then(function (r) {
    if (!r || r.error) { notify('The file is no longer there', 'error'); return; }
    S.edit.text = r.text; S.edit.saved = r.text; S.edit.hash = r.hash;
    renderReader();
    focusEditor();
    refreshView(r.path);
  });
}
function conflictPrompt() {
  openDialog({
    title: 'This file changed on disk', hint: 'Another program saved a newer version. Reload to take it and drop your edits, or overwrite it with yours.',
    buttons: [{ label: 'Reload', primary: true, run: reloadEdit }, { label: 'Overwrite', danger: true, run: function () { saveEdit(true); } }, { label: 'Keep editing', cancel: true }]
  });
}

function exitEdit(render) {
  var path = S.edit && S.edit.path;
  S.edit = null;
  if (render === false || !S.doc) return;
  renderReader();
  bridge('open_doc', path).then(function (doc) {
    if (doc && !doc.error && !S.edit && S.path === path && doc.hash !== S.doc.hash) { S.doc = doc; renderReader(); }
  });
}

/* Leave the editor; unsaved changes ask first. next, when given, runs once the editor is closed. */
function leaveEdit(next) {
  if (!S.edit) { if (next) next(); return; }
  if (!editDirty()) { exitEdit(!next); if (next) next(); return; }
  openDialog({
    title: 'Unsaved changes', hint: 'Leaving now drops what you typed since the last save.',
    buttons: [
      { label: 'Save', primary: true, run: function () { saveEdit().then(function (ok) { if (ok) { exitEdit(!next); if (next) next(); } }); } },
      { label: 'Discard', danger: true, run: function () { exitEdit(!next); if (next) next(); } },
      { label: 'Keep editing', cancel: true }
    ]
  });
}
/* True when an open editor intercepted a navigation; the navigation reruns once the editor is closed. */
function editGuard(next) { if (!S.edit) return false; leaveEdit(next); return true; }
