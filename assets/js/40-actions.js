/* One action registry drives every hotkey; click delegation handles rows, chips, links and the outline. */
var ACTIONS = [];
function act(id, label, icon, keys, run, opts) {
  ACTIONS.push({ id: id, label: label, icon: icon, keys: keys, run: run, match: (opts || {}).match || {} });
}

act('browse', 'Browse docs', 'search', ['z'], function () { if (S.browse) closeBrowse(); else openBrowse(); });
act('outline', 'Toggle outline', 'list', ['m'], function () { if (S.doc) setOutline(!S.outline); });
act('width', 'Toggle full or narrow width', 'move-horizontal', ['w'], function () { S.narrow = !S.narrow; applyWidth(); saveState(); });
act('zoom-in', 'Zoom in', 'zoom-in', ['+'], function () { setZoom(S.zoom + 1); }, { match: { alt: '=' } });
act('zoom-out', 'Zoom out', 'zoom-out', ['-'], function () { setZoom(S.zoom - 1); });
act('zoom-reset', 'Reset zoom', 'maximize', ['0'], function () { setZoom(2); });
act('close-doc', 'Close document', 'x', ['Ctrl+F4'], function () { if (S.doc) closeDoc(); });

function matchAction(e, wantCtrl) {
  return ACTIONS.filter(function (a) {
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
    if (!$('#menu').hidden) closeMenu();
    else if (S.browse) closeBrowse();
    return;
  }
  var ctrl = e.ctrlKey || e.metaKey;
  if (ctrl) {
    var hit = matchAction(e, true);
    if (hit) { e.preventDefault(); hit.run(); }
    return;
  }
  var tag = (e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || e.altKey) return;
  if (S.browse && browseKey(e)) return;
  var action = matchAction(e, false);
  if (action) { e.preventDefault(); action.run(); }
}

function browseKey(e) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (S.vis.length) setCursor(Math.max(0, Math.min(S.vis.length - 1, S.cursor + (e.key === 'ArrowDown' ? 1 : -1))), true);
    return true;
  }
  if (e.key === 'Enter' || e.key === ' ') {
    var p = S.vis[S.cursor];
    if (e.target.closest && e.target.closest('[data-filter], #menu, #clear-btn')) return false;
    if (p) { e.preventDefault(); openDoc(p); }
    return true;
  }
  return false;
}

function onClick(e) {
  var t = e.target, a = t.closest('a');
  var mi = t.closest('[data-mi]'), fl = t.closest('[data-filter]');
  if (mi) { var it = menuItems[+mi.getAttribute('data-mi')]; if (it) { if (!it.keep) closeMenu(); it.run(); } return; }
  if (!t.closest('#menu')) closeMenu();
  if (fl) { var r = fl.getBoundingClientRect(); filterMenu(fl.getAttribute('data-filter'), r.left, r.bottom + 4); return; }
  if (t.closest('#clear-btn')) { S.filters = {}; renderBrowse(); if (S.vis.length) setCursor(0, false); return; }
  if (t.id === 'browse-overlay') { closeBrowse(); return; }
  var op = t.closest('[data-open]');
  if (op) { e.preventDefault(); openDoc(op.getAttribute('data-open')); return; }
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
