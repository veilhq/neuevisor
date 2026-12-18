/* Command bar items: what each mode lists, and how one item renders. */
var CB_ACTIONS_HOME = ['browse', 'directory', 'apps', 'roadmap', 'range', 'logs', 'settings', 'screensaver', 'help', 'reindex', 'new-work', 'new-idea', 'new-research', 'scratch'];
var CB_DOC_LIMIT = 8;
var JUMP_ID = /^wi[-\s]?(\d+)$/i;

function actionItem(a) {
  return { kind: 'action', icon: a.icon, title: a.label, keys: a.keys, run: function () { closeCb(); a.run(); } };
}
function docItem(d, section, snippetText, extra) {
  var ts = extra && extra.ts;
  var it = { kind: 'doc', d: d, run: function () { closeCb(); openDoc(d.path, null, section); } };
  if (section || snippetText) it.sub = (section ? '<span class="legend">' + esc(section) + '</span>' : '') + (ts ? hl(snippetText || '', ts) : esc(snippetText || ''));
  else it.sub = '<span class="legend">' + esc(typeLabel(d.type)) + '</span>' + esc(d.project);
  it.titleHtml = ts ? hl(d.title, ts) : esc(d.title);
  Object.keys(extra || {}).forEach(function (k) { if (k !== 'ts') it[k] = extra[k]; });
  return it;
}
function pathDoc(path) { return S.byPath[path] || null; }

function recentDocs() {
  var seen = S.docs.filter(function (d) { return S.seen[d.path]; }).sort(function (a, b) { return S.seen[b.path] - S.seen[a.path]; });
  var rest = S.docs.filter(function (d) { return !S.seen[d.path]; }).sort(function (a, b) { return a.m - b.m; });
  return seen.concat(rest).slice(0, RECENT_MAX);
}
function openWorkByStatus() {
  var counts = {}, max = 1;
  S.docs.forEach(function (d) {
    if (d.type !== 'work-item' || !d.status || statusState(d.status) === 'done') return;
    counts[d.status] = (counts[d.status] || 0) + 1;
    if (counts[d.status] > max) max = counts[d.status];
  });
  return Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a] || a.localeCompare(b); }).map(function (s) {
    return { kind: 'status', s: s, c: counts[s], filled: Math.max(1, Math.round(counts[s] / max * 8)), group: 'Open work by status',
      run: function () { closeCb(); openBrowse({ type: ['Work item'], status: [s] }); } };
  });
}

function refItem(r) {
  var title = (r.glyph ? r.glyph + '  ' : '') + (r.title || r.copy);
  return { kind: 'ref', icon: r.command ? 'terminal' : 'copy', title: title, sub: '<span class="legend">' + esc(r.section || r.sheet) + '</span>' + esc(r.desc || ''),
    right: 'Copy', run: function () { closeCb(); copyText(r.copy); } };
}
function copyText(text) {
  bridge('copy_text', text).then(function (ok) {
    notify(ok ? 'Copied ' + (text.length > 40 ? text.slice(0, 40) + '...' : text) : 'Copy failed', ok ? 'success' : 'error');
  });
}

/* Every folder that holds docs, with ancestors, and its recursive doc count. Rebuilt when the catalog changes. */
var CB_DIR_LIMIT = 5, cbDirCache = { docs: null, list: [] };
function allFolders() {
  if (cbDirCache.docs === S.docs) return cbDirCache.list;
  var counts = {};
  S.docs.forEach(function (d) {
    var parts = (d.folder || '').split('/').filter(Boolean);
    for (var i = 1; i <= parts.length; i++) { var p = parts.slice(0, i).join('/'); counts[p] = (counts[p] || 0) + 1; }
  });
  cbDirCache = { docs: S.docs, list: Object.keys(counts).map(function (p) { return { path: p, name: p.slice(p.lastIndexOf('/') + 1), count: counts[p] }; }) };
  return cbDirCache.list;
}
/* Folders whose name or path matches every query term; name-prefix hits first, then shallower paths. */
function cbDirItems(q) {
  var ts = q.toLowerCase().split(/\s+/).filter(Boolean);
  function rank(f) { var n = f.name.toLowerCase(); return (n.indexOf(ts[0]) === 0 ? 0 : n.indexOf(ts[0]) > 0 ? 1 : 2) * 100 + f.path.split('/').length; }
  return allFolders().filter(function (f) { var p = f.path.toLowerCase(); return ts.every(function (t) { return p.indexOf(t) >= 0; }); })
    .sort(function (a, b) { return rank(a) - rank(b) || a.path.localeCompare(b.path); }).slice(0, CB_DIR_LIMIT)
    .map(function (f) {
      return { kind: 'dir', icon: 'folder', title: f.name, sub: '<span class="legend">' + esc(f.path) + '</span>' + pad2(f.count) + ' docs',
        run: function () { closeCb(); openDir(f.path); } };
    });
}

function cbDocItems(q, ts, taken) {
  var out = [], local = CB.local && CB.local.q === q ? CB.local.data : null, kw = CB.kw && CB.kw.q === q ? CB.kw.hits : [];
  var seen = {};
  taken.forEach(function (p) { seen[p] = true; });
  (local ? local.docs : []).concat(kw).forEach(function (h) {
    var d = pathDoc(h.path);
    if (!d || seen[h.path] || out.length >= CB_DOC_LIMIT) return;
    seen[h.path] = true;
    out.push(docItem(d, h.section, h.snippet, { ts: ts, group: 'Documents' }));
  });
  taken.length = 0; Object.keys(seen).forEach(function (p) { taken.push(p); });
  return out;
}
function cbSemanticItems(taken) {
  var out = [], sem = CB.sem;
  CB.semLoading = !!sem && sem.mode !== 'semantic' && (sem.state === 'loading' || sem.state === 'starting');
  if (!sem || sem.mode !== 'semantic') return out;
  sem.hits.forEach(function (h) {
    var d = pathDoc(h.path);
    if (!d || taken.indexOf(h.path) >= 0) return;
    out.push(docItem(d, h.section, h.snippet, { group: 'Semantic', match: Math.min(1, Math.max(0.2, h.score || 0.2)) }));
  });
  return out;
}

function cbBuild() {
  var raw = cbRaw(), q = raw.trim(), items = [], ts = terms(q), label = CB.mode === 'search' ? 'Search' : 'Command';
  function put(group, list) { list.forEach(function (it) { it.group = it.group || group; items.push(it); }); }
  CB.semLoading = false;
  if (raw.charAt(0) === '>') {
    var aq = raw.slice(1).trim().toLowerCase();
    label = 'Actions';
    visibleActions().filter(function (a) { return !aq || a.label.toLowerCase().indexOf(aq) >= 0; }).forEach(function (a) { var it = actionItem(a); it.group = a.group; items.push(it); });
  } else if (!q) {
    put('Recent activity', recentDocs().map(function (d) { return docItem(d, '', '', { right: rel(S.seen[d.path] ? minutesAgo(S.seen[d.path]) : d.m) }); }));
    if (CB.mode === 'command') {
      put('Actions', CB_ACTIONS_HOME.map(actById).filter(function (a) { return a && isVisible(a); }).map(actionItem));
      put('Open work by status', openWorkByStatus());
    }
  } else {
    var local = CB.local && CB.local.q === q ? CB.local.data : null, taken = [];
    var jumps = local ? local.jump : [], idm = JUMP_ID.exec(q);
    if (jumps.length) label = 'Jump';
    put('Jump', jumps.map(function (j) { taken.push(j.path); return pathDoc(j.path) && docItem(pathDoc(j.path), '', '', { right: j.via === 'id' ? 'ID' : 'File' }); }).filter(Boolean));
    if (idm && local && !jumps.length) items.push({ kind: 'none', group: 'Jump', msg: 'No document with ID WI-' + parseInt(idm[1], 10) });
    if (!idm) put('Folders', cbDirItems(q));
    if (CB.mode === 'command') {
      put('Actions', visibleActions().filter(function (a) { return a.label.toLowerCase().indexOf(q.toLowerCase()) >= 0; }).slice(0, 4).map(actionItem));
    }
    var docs = cbDocItems(q, ts, taken);
    put('Documents', docs);
    put('Reference', (local ? local.reference : []).map(refItem));
    put('Semantic', cbSemanticItems(taken));
    if (!items.length && local) items.push({ kind: 'none', group: 'Results', msg: 'Nothing matches "' + q + '"' });
  }
  CB.items = items; CB.label = label;
  if (CB.idx >= items.length) CB.idx = Math.max(0, items.length - 1);
  while (CB.idx < items.length - 1 && items[CB.idx].kind === 'none') CB.idx++;
}

function cbEnter() { return '<span class="cb-enter">' + ic('corner-down-left', 'ic-sm') + '</span>'; }
function cbItemHtml(it, i) {
  var act = i === CB.idx ? ' is-active' : '', head = '<button class="cb-item' + act + '" data-ci="' + i + '" role="option">';
  if (it.kind === 'none') return '<div class="cb-empty">' + esc(it.msg) + '</div>';
  if (it.kind === 'status') {
    return head + '<span>' + tile(statusState(it.s), 'tile-md') + '</span><span class="cb-title">' + esc(it.s) + '</span>' +
      '<span class="cb-right"><span class="num">' + pad2(it.c) + '</span><span class="cb-bar">' + cellBar(it.filled, 8) + '</span>' + cbEnter() + '</span></button>';
  }
  if (it.kind === 'doc') {
    var d = it.d, lead = d.status ? tile(statusState(d.status), 'tile-md') : '<span class="lead">' + ic(typeIcon(d.type), 'ic-sm') + '</span>';
    var right = it.match ? '<span class="cb-bar">' + cellBar(Math.max(1, Math.round(it.match * 5)), 5) + '</span>' : (it.right ? '<span>' + esc(it.right) + '</span>' : '');
    return head + '<span>' + lead + '</span><div class="cb-text"><div class="cb-title">' + it.titleHtml + '</div><div class="cb-sub">' + it.sub + '</div></div><span class="cb-right">' + right + cbEnter() + '</span></button>';
  }
  if (it.kind === 'action') return head + '<span class="lead">' + ic(it.icon, 'ic-sm') + '</span><span class="cb-title cb-act">' + esc(it.title) + '</span><span class="cb-right">' + keysHtml(it.keys) + cbEnter() + '</span></button>';
  return head + '<span class="lead">' + ic(it.icon, 'ic-sm') + '</span><div class="cb-text"><div class="cb-title">' + esc(it.title) + '</div><div class="cb-sub">' + (it.sub || '') + '</div></div><span class="cb-right">' + (it.right ? '<span class="legend">' + esc(it.right) + '</span>' : '') + cbEnter() + '</span></button>';
}
