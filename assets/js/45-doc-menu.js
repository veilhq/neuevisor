/* Organize actions for one document (status, tags, move to done, delete) and where they surface:
   the context menu, the row hover buttons and the command bar. */
var ROW_ACTS = [
  { k: 'status', icon: 'circle-dashed', label: 'Set status' },
  { k: 'tags', icon: 'tag', label: 'Edit tags' },
  { k: 'done', icon: 'circle-check', label: 'Move to done' },
  { k: 'delete', icon: 'trash', label: 'Delete' }
];

function isTodo(path) { return path.indexOf('work/to-do/') === 0; }
function docLabel(path) { return (S.byPath[path] || { title: path }).title; }
/* The document an action applies to: the open one, else the browse cursor. */
function targetPath() { return S.doc ? S.path : (S.browse && S.vis[S.cursor]) || null; }

/* Reload the catalog and whichever page is showing so a write is visible straight away. */
function refreshView(path) {
  return loadCatalog().then(function () {
    if (S.doc && path === S.path) {
      return bridge('open_doc', S.path).then(function (doc) {
        if (!doc || doc.error || !S.doc) return;
        S.doc = doc;
        if (!S.edit) renderReader();
      });
    }
    if (S.browse) { updateBrowse(); return null; }
    if (S.dirPath !== null) {
      return bridge('list_directory', S.dirPath).then(function (data) {
        if (data && !data.error) { S.dirData = data; renderDirectory(); } else openDir('');
      });
    }
    return null;
  });
}

function withHash(path, fn) {
  if (S.edit && S.edit.path === path && editDirty()) { notify('Save or discard your edits first', 'warn'); return; }
  if (S.doc && S.path === path && S.doc.hash) { fn(S.doc.hash); return; }
  bridge('read_for_edit', path).then(function (r) {
    if (!r || r.error) { notify('That document is no longer there', 'error'); return; }
    fn(r.hash);
  });
}

function failText(res, fallback) {
  if (!res) return fallback;
  if (res.violations && res.violations.length) return res.violations.map(function (v) { return v.message; }).join(' ');
  return res.error || fallback;
}
/* Report a write's outcome; true when it went through. */
function writeResult(res, okMsg) {
  if (res && res.conflict) { notify('That file changed on disk. Reopen it and try again', 'warn'); return false; }
  if (!res || res.error || !(res.ok || res.success)) { notify(failText(res, 'The change was not saved'), 'error'); return false; }
  if (okMsg) notify(okMsg, 'success');
  return true;
}
function afterMove(res, path) {
  var next = res.new_path || path;
  loadCatalog().then(function () { if (S.path === path && next !== path) { S.edit = null; openDoc(next); } else refreshView(path); });
}

function applyStatus(path, status) {
  withHash(path, function (hash) {
    bridge('set_status', path, status, hash).then(function (res) {
      if (writeResult(res, 'Status set to ' + status)) afterMove(res, path);
    });
  });
}
function setStatusFor(path) {
  bridge('doc_options', path).then(function (o) {
    if (!o || o.error) { notify('Could not read that document', 'error'); return; }
    openDialog({
      title: 'Set status', hint: docLabel(path) + (o.status ? ' is ' + o.status : ''),
      choices: o.statuses.map(function (s) { return { label: s, icon: s === o.status ? 'circle-check' : 'circle-dashed', on: s === o.status, run: function () { applyStatus(path, s); } }; }),
      buttons: [{ label: 'Cancel', cancel: true }]
    });
  });
}
function editTagsFor(path) {
  bridge('doc_options', path).then(function (o) {
    if (!o || o.error) { notify('Could not read that document', 'error'); return; }
    openDialog({
      title: 'Edit tags', hint: 'Comma separated, from the tag registry. ' + docLabel(path),
      input: { value: o.tags.join(', '), placeholder: 'tag, tag', label: 'Tags', list: o.known_tags },
      validate: function () { return ''; },
      buttons: [{ label: 'Save tags', primary: true, run: function (v) {
        var tags = v.split(',').map(function (t) { return t.trim(); }).filter(Boolean);
        withHash(path, function (hash) {
          bridge('set_tags', path, tags, hash).then(function (res) { if (writeResult(res, 'Tags updated')) refreshView(path); });
        });
      } }, { label: 'Cancel', cancel: true }]
    });
  });
}
function moveDoneFor(path) {
  if (!isTodo(path)) { notify('Only a work item in to-do can move to done', 'info'); return; }
  bridge('move_done', path).then(function (res) { if (writeResult(res, 'Moved to done')) afterMove(res, path); });
}
function deleteFor(path) {
  openDialog({
    title: 'Delete this document?', hint: docLabel(path) + ' - ' + path + '. The file is removed and cannot be brought back.',
    buttons: [{ label: 'Delete', danger: true, run: function () {
      bridge('delete_doc', path).then(function (res) {
        if (!writeResult(res, 'Deleted')) return;
        if (S.path === path) leaveDeleted(path); else refreshView(path);
      });
    } }, { label: 'Cancel', cancel: true }]
  });
}
function leaveDeleted(path) {
  var folder = path.indexOf('/') < 0 ? '' : path.slice(0, path.lastIndexOf('/'));
  S.edit = null; S.doc = null; S.path = null; S.back = null;
  loadCatalog().then(function () {
    return bridge('list_directory', folder).then(function (d) { if (d && !d.error) openDir(folder); else goHome(); });
  });
}

function runRowAct(k, path) {
  if (k === 'status') setStatusFor(path);
  else if (k === 'tags') editTagsFor(path);
  else if (k === 'done') moveDoneFor(path);
  else if (k === 'delete') deleteFor(path);
}
function rowActionsHtml(path) {
  return '<span class="row-actions">' + ROW_ACTS.filter(function (a) { return a.k !== 'done' || isTodo(path); }).map(function (a) {
    return '<button class="icon-btn" data-row-act="' + a.k + '" data-path="' + esc(path) + '" data-tooltip="' + a.label + '" aria-label="' + a.label + '">' + ic(a.icon, 'ic-sm') + '</button>';
  }).join('') + '</span>';
}

function docMenuItems(path) {
  var open = path === S.path && S.doc, items = [];
  if (open) items.push({ label: 'Edit', icon: 'pencil', run: function () { startEdit(); } });
  else items.push({ label: 'Open', icon: 'arrow-up-right', run: function () { openDoc(path); } });
  ROW_ACTS.forEach(function (a) {
    if (a.k === 'delete') items.push({ sep: true });
    if (a.k === 'done' && !isTodo(path)) return;
    items.push({ label: a.label, icon: a.icon, danger: a.k === 'delete', run: function () { runRowAct(a.k, path); } });
  });
  return items;
}

function showMenu(x, y, items) {
  var m = $('#menu');
  menuItems = items;
  m.innerHTML = items.map(function (it, i) {
    if (it.sep) return '<div class="menu-item-separator"></div>';
    return '<button class="menu-item' + (it.danger ? ' menu-item-danger' : '') + '" role="menuitem" data-mi="' + i + '">' + ic(it.icon, 'menu-item-icon') + '<span class="menu-item-label">' + esc(it.label) + '</span></button>';
  }).join('');
  m.classList.remove('visible', 'flip-up', 'flip-end');
  m.hidden = false;
  m.style.left = x + 'px'; m.style.top = y + 'px';
  if (y + m.offsetHeight > window.innerHeight) { m.classList.add('flip-up'); m.style.top = Math.max(0, y - m.offsetHeight) + 'px'; }
  if (x + m.offsetWidth > window.innerWidth) m.style.left = Math.max(0, window.innerWidth - m.offsetWidth - 8) + 'px';
  requestAnimationFrame(function () { m.classList.add('visible'); });
}

document.addEventListener('contextmenu', function (e) {
  var t = e.target, row = t.closest('.dir-item, .row, .backlink-open'), path = null;
  if (t.closest('#editor, input, textarea')) return;
  if (row) path = row.getAttribute('data-open');
  else if (S.doc && t.closest('.doc-main')) path = S.path;
  if (!path) return;
  e.preventDefault();
  showMenu(e.clientX, e.clientY, docMenuItems(path));
});

function toggleTaskAt(li) {
  var line = parseInt(li.getAttribute('data-line'), 10), path = S.path, want = li.classList.contains('task-open');
  if (!path || isNaN(line) || S.edit) return;
  withHash(path, function (hash) {
    bridge('toggle_task', path, line, want, hash).then(function (res) {
      if (writeResult(res, null)) refreshView(path);
    });
  });
}

document.addEventListener('click', function (e) {
  var li = e.target.closest && e.target.closest('.doc-body li.task');
  if (li && !e.target.closest('a')) { toggleTaskAt(li); return; }
  if (e.target.closest && e.target.closest('.doc-header-chip-status') && S.path && S.doc && !S.edit) setStatusFor(S.path);
});
