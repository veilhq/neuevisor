/* One action registry drives every hotkey; click delegation handles rows, chips, links and the outline. */
var ACTIONS = [];
function act(id, label, icon, keys, run, opts) {
  opts = opts || {};
  ACTIONS.push({ id: id, label: label, icon: icon, keys: keys, run: run, match: opts.match || {}, group: opts.group || 'General', visible: opts.visible });
}
/* Actions a view hides until its settings exist stay out of the command bar, the help and the hotkeys. */
function isVisible(a) { return !a.visible || a.visible(); }
function visibleActions() { return ACTIONS.filter(isVisible); }
function actById(id) { return ACTIONS.filter(function (a) { return a.id === id; })[0]; }
function keyParts(k) {
  if (k === '+') return ['+'];
  var p = k.split('+'), ctrl = p.length > 1;
  return p.map(function (x) { return ctrl && x.length === 1 ? x.toUpperCase() : x; });
}
function keysHtml(keys) {
  return keys && keys.length ? '<span class="kbd-seq">' + keyParts(keys[0]).map(function (k) { return '<span class="kbd">' + esc(k) + '</span>'; }).join('') + '</span>' : '';
}

act('command-bar', 'Open the command bar', 'command', ['Ctrl+k'], function () { if (CB.open) closeCb(); else openCb('command'); }, { group: 'Navigate' });
act('search', 'Search docs', 'search', ['/'], function () { openCb('search'); }, { group: 'Navigate' });
act('actions-mode', 'List every action', 'terminal', ['>'], function () { openCb('command', '>'); }, { group: 'Navigate' });
act('browse', 'Browse docs', 'filter', ['z'], function () { if (S.browse) closeBrowse(); else openBrowse(); }, { group: 'Navigate' });
act('directory', 'Open the directory', 'folder', ['g'], function () { openDir(''); }, { group: 'Navigate' });
act('apps', 'Show the apps', 'grid', ['a'], function () { if (launcherOpen()) setLauncher(false); else openLauncher(); }, { group: 'Navigate' });
act('help', 'Show keyboard help', 'keyboard', ['?'], function () { if (helpOpen()) closeHelp(); else openHelp(); }, { group: 'Navigate' });
act('outline', 'Toggle outline', 'list', ['m'], function () { if (S.doc) setOutline(!S.outline); }, { group: 'Reader' });
act('width', 'Toggle full or narrow width', 'move-horizontal', ['w'], function () { S.narrow = !S.narrow; applyWidth(); saveState(); }, { group: 'Reader' });
act('zoom-in', 'Zoom in', 'zoom-in', ['+'], function () { setZoom(S.zoom + 1); }, { match: { alt: '=' }, group: 'Reader' });
act('zoom-out', 'Zoom out', 'zoom-out', ['-'], function () { setZoom(S.zoom - 1); }, { group: 'Reader' });
act('zoom-reset', 'Reset zoom', 'maximize', ['0'], function () { setZoom(2); }, { group: 'Reader' });
act('home', 'Close and go home', 'x', ['Esc', 'Ctrl+F4'], function () { if (!atHome()) closeDoc(); }, { group: 'Navigate' });
act('export', 'Export the document as HTML', 'download', ['x'], function () { exportDoc(); }, { group: 'Window' });
act('fullscreen', 'Toggle fullscreen', 'maximize', ['f', 'F11'], function () { bridge('toggle_fullscreen'); }, { group: 'Window' });
act('reindex', 'Refresh: reload docs, reindex, rebuild the page', 'refresh-cw', ['r'], function () { fullRefresh(); }, { group: 'Window' });
act('roadmap', 'Open the roadmap', 'route', [], function () { openView('roadmap'); }, { group: 'Views', visible: function () { return S.views.roadmap; } });
act('range', 'Open the range dashboard', 'network', [], function () { openView('range'); }, { group: 'Views', visible: function () { return S.views.range.length > 0; } });
act('logs', 'Open the logs', 'align-left', ['l'], function () { if (S.view && S.view.id === 'logs') closeDoc(); else openView('logs'); }, { group: 'Views' });
act('settings', 'Open settings', 'sliders', [','], function () { if (S.view && S.view.id === 'settings') closeDoc(); else openView('settings'); }, { group: 'Views' });
act('screensaver', 'Start the screensaver', 'monitor', ['s'], function () { ssStartNow(); }, { group: 'Window' });

function matchAction(e, wantCtrl) {
  return visibleActions().filter(function (a) {
    return a.keys.some(function (k) {
      var ctrl = k.indexOf('Ctrl+') === 0, key = ctrl ? k.slice(5) : k;
      if (ctrl !== wantCtrl) return false;
      if (key.length === 1 && key >= 'a' && key <= 'z') return e.key.toLowerCase() === key && !e.shiftKey;
      return e.key === key || e.key === a.match.alt;
    });
  })[0];
}

function onKeydown(e) {
  if (e.key === 'Escape') {
    if (dialogOpen()) closeDialog(true);
    else if (roadDetailOpen()) closeRoadDetail();
    else if (!$('#menu').hidden) closeMenu();
    else if (CB.open) closeCb();
    else if (helpOpen()) closeHelp();
    else if (launcherOpen()) setLauncher(false);
    else if (S.edit) leaveEdit();
    else if (!atHome()) closeDoc();
    return;
  }
  if (dialogOpen() || roadDetailOpen()) {
    if (e.key === 's' && !e.ctrlKey && !e.metaKey && !e.altKey) e.preventDefault();
    return;
  }
  var ctrl = e.ctrlKey || e.metaKey;
  if (ctrl) {
    var hit = matchAction(e, true);
    if (hit) { e.preventDefault(); hit.run(); }
    return;
  }
  var tag = (e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select' || e.altKey) return;
  if (e.key === 'Backspace' && S.dirPath !== null && !overlayOpen()) { e.preventDefault(); dirUp(); return; }
  if (S.browse && browseKey(e)) return;
  var action = matchAction(e, false);
  if (action) { e.preventDefault(); action.run(); }
}

function browseKey(e) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (e.key === 'ArrowUp' && S.cursor <= 0) { $('#browse-q').focus(); return true; }
    if (S.vis.length) setCursor(Math.max(0, Math.min(S.vis.length - 1, S.cursor + (e.key === 'ArrowDown' ? 1 : -1))), true);
    return true;
  }
  if (e.key === 'Enter' || e.key === ' ') {
    var p = S.vis[S.cursor];
    if (e.target.closest && e.target.closest('button, #menu')) return false;
    if (e.key === ' ' && !(e.target.closest && e.target.closest('.row'))) return false;
    if (p) { e.preventDefault(); openDoc(p); }
    return true;
  }
  return false;
}

function onClick(e) {
  var t = e.target, a = t.closest('a');
  var mi = t.closest('[data-mi]');
  if (extraClick(t, e)) return;
  if (mi) { var it = menuItems[+mi.getAttribute('data-mi')]; if (it) { if (!it.keep) closeMenu(); it.run(); } return; }
  if (!t.closest('#menu')) closeMenu();
  if (S.browse && browseClick(t)) return;
  if (t.closest('#home-btn')) { goHome(); return; }
  var ab = t.closest('[data-act]');
  if (ab) { actById(ab.getAttribute('data-act')).run(); return; }
  var op = t.closest('[data-open]');
  if (op) { e.preventDefault(); openDoc(op.getAttribute('data-open')); return; }
  var cp = t.closest('[data-copy-section]');
  if (cp) { copySection(cp); return; }
  var fold = t.closest('.section-toggle');
  if (fold) { var s = fold.closest('section'); setSection(s, !s.classList.contains('is-open')); return; }
  var sec = t.closest('[data-sec]');
  if (sec) { scrollToId(sec.getAttribute('data-sec')); return; }
  if (a) bodyLink(e, a);
}

function bodyLink(e, a) {
  e.preventDefault();
  var doc = a.getAttribute('data-doc'), href = a.getAttribute('href') || '';
  if (doc) {
    var parts = doc.split('#');
    openDoc(parts[0], parts[1] ? 'doc-' + parts[1] : null);
  } else if (href.charAt(0) === '#' && href.length > 1) scrollToId(href.slice(1));
  else if (/^https?:/i.test(href)) bridge('open_external', href);
}

document.addEventListener('keydown', onKeydown);
document.addEventListener('click', onClick);
document.addEventListener('focusin', function (e) {
  var row = e.target.closest && e.target.closest('#browse-scroll .row');
  if (row) { var i = S.vis.indexOf(row.getAttribute('data-row')); if (i >= 0 && i !== S.cursor) setCursor(i, false); }
});
