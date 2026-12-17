/* Browse overlay: filter chips, Recent and Latest groups, keyboard cursor. */
function recencyVals(d) {
  var v = [];
  if (d.m <= 1440) v.push('Today');
  if (d.m <= 10080) v.push('7 days');
  if (d.m <= 43200) v.push('30 days');
  return v;
}
var FILTERS = [
  { k: 'type', label: 'Type', get: function (d) { return [typeLabel(d.type)]; } },
  { k: 'project', label: 'Project', get: function (d) { return d.project ? [d.project] : []; } },
  { k: 'status', label: 'Status', get: function (d) { return d.status ? [d.status] : []; } },
  { k: 'tag', label: 'Tag', get: function (d) { return d.tags; } },
  { k: 'recency', label: 'Recency', get: recencyVals, fixed: ['Today', '7 days', '30 days'] },
  { k: 'folder', label: 'Folder', get: function (d) { return d.folder ? [d.folder] : []; } },
  { k: 'scope', label: 'Scope', get: function (d) { return d.scope ? [d.scope] : []; } }
];
function fdef(k) { return FILTERS.filter(function (f) { return f.k === k; })[0]; }
function passes(d, skip) {
  return FILTERS.every(function (f) {
    var sel = S.filters[f.k];
    if (f.k === skip || !sel || !sel.length) return true;
    var vals = f.get(d);
    return sel.some(function (s) { return vals.indexOf(s) >= 0; });
  });
}
function filtered() { return S.docs.filter(function (d) { return passes(d); }); }
function facetOptions(f) {
  var counts = {};
  S.docs.forEach(function (d) { if (passes(d, f.k)) f.get(d).forEach(function (v) { counts[v] = (counts[v] || 0) + 1; }); });
  var names = f.fixed ? f.fixed.slice() : Object.keys(counts).sort();
  (S.filters[f.k] || []).forEach(function (s) { if (names.indexOf(s) < 0) names.push(s); });
  return names.map(function (n) { return { n: n, c: counts[n] || 0 }; });
}
function filterActive() { return FILTERS.some(function (f) { return S.filters[f.k] && S.filters[f.k].length; }); }

function leadHtml(d) {
  return d.status ? tile(statusState(d.status), 'tile-md') : '<span class="row-lead">' + ic(typeIcon(d.type), 'ic-sm') + '</span>';
}
function rowHtml(d, minutes) {
  var idTxt = d.workId ? '<span class="row-id">' + esc(d.workId) + '</span>' : '';
  var meta = [idTxt, esc(typeLabel(d.type).toLowerCase()), esc(d.project)].filter(Boolean).join('<span> - </span>');
  var open = d.path === S.path ? ' is-open' : '';
  var cur = S.vis[S.cursor] === d.path ? ' is-cursor' : '';
  return '<div class="row' + open + cur + '" role="option" tabindex="0" data-open="' + esc(d.path) + '" data-row="' + esc(d.path) + '">' +
    '<span>' + leadHtml(d) + '</span><div class="row-text"><div class="row-title">' + esc(d.title) + '</div><div class="row-meta">' + meta + '</div></div>' +
    '<div class="row-side"><span class="row-time">' + rel(minutes) + '</span></div></div>';
}
function groupHead(icon, label, count) {
  return '<div class="group-head">' + ic(icon, 'ic-sm') + '<span class="legend">' + esc(label) + '</span><span class="legend num">' + pad2(count) + '</span></div>';
}

function browseGroups(docs) {
  var rec = [];
  if (!filterActive()) {
    rec = docs.filter(function (d) { return seenMinutes(d) < RECENT_WINDOW_MIN; })
      .sort(function (a, b) { return seenMinutes(a) - seenMinutes(b); }).slice(0, RECENT_MAX);
  }
  var rest = docs.filter(function (d) { return rec.indexOf(d) < 0; }).sort(function (a, b) { return a.m - b.m; });
  return { rec: rec, rest: rest, shown: rest.slice(0, BROWSE_MAX - rec.length) };
}
function browseListHtml(docs, vis) {
  if (!docs.length) return '<div class="list-empty">No docs match these filters.</div>';
  var g = browseGroups(docs), html = '';
  if (g.rec.length) {
    html += groupHead('history', 'Recent', g.rec.length);
    g.rec.forEach(function (d) { vis.push(d.path); html += rowHtml(d, seenMinutes(d)); });
  }
  if (g.rec.length && g.shown.length) html += groupHead('clock', 'Latest', g.shown.length);
  g.shown.forEach(function (d) { vis.push(d.path); html += rowHtml(d, d.m); });
  if (g.rest.length > g.shown.length) html += '<div class="browse-more legend">' + pad2(g.rest.length - g.shown.length) + ' more - add a filter</div>';
  return html;
}
function renderBrowse() {
  var docs = filtered(), vis = [];
  $('#browse-scroll').innerHTML = browseListHtml(docs, vis);
  S.vis = vis;
  if (S.cursor >= vis.length) S.cursor = vis.length - 1;
  $('#browse-count').textContent = pad2(docs.length) + ' of ' + pad2(S.docs.length) + ' docs';
  $('#clear-btn').hidden = !filterActive();
  $('#chip-row').innerHTML = FILTERS.map(function (f) {
    var n = (S.filters[f.k] || []).length;
    return '<button class="status-chip ' + (n ? 'status-chip-outlined-accent status-chip-selected' : 'status-chip-outlined-muted') + '" data-filter="' + f.k + '" aria-haspopup="menu">' + f.label + (n ? ' ' + pad2(n) : '') + '</button>';
  }).join('');
}
function setCursor(i, focus) {
  S.cursor = i;
  $$('.row.is-cursor').forEach(function (r) { r.classList.remove('is-cursor'); });
  var p = S.vis[i], row = p && $('#browse-scroll .row[data-row="' + p.replace(/"/g, '\\"') + '"]');
  if (!row) return;
  row.classList.add('is-cursor');
  if (focus) row.focus({ preventScroll: true });
  row.scrollIntoView({ block: 'nearest' });
}
function openBrowse() {
  closeMenu();
  S.browse = true; S.cursor = -1;
  $('#browse-overlay').hidden = false;
  renderBrowse();
  if (S.vis.length) setCursor(0, false);
  loadCatalog().then(function () { if (S.browse) { renderBrowse(); if (S.cursor < 0 && S.vis.length) setCursor(0, false); } });
}
function closeBrowse() { S.browse = false; closeMenu(); $('#browse-overlay').hidden = true; }

/* ===== Filter menu ===== */
var menuItems = [], menuKind = null;
function showMenu(x, y, items, kind) {
  var m = $('#menu'), refresh = kind === 'filter' && menuKind === 'filter' && m.classList.contains('visible'), st = m.scrollTop;
  menuItems = items; menuKind = kind || 'context';
  m.innerHTML = items.map(function (it, i) {
    var lead = it.icon ? ic(it.icon, 'menu-item-icon') : '<span class="menu-item-icon"></span>';
    return '<button class="menu-item' + (it.on ? ' menu-item-on' : '') + '" data-mi="' + i + '" role="menuitem">' + lead + '<span class="menu-item-label">' + esc(it.label) + '</span>' +
      (it.right !== undefined ? '<span class="legend">' + esc(it.right) + '</span>' : '') + (it.on ? ic('check', 'ic-sm menu-item-check') : '') + '</button>';
  }).join('');
  if (refresh) { m.scrollTop = st; return; }
  m.classList.remove('visible'); m.hidden = false;
  var w = m.offsetWidth, h = m.offsetHeight;
  m.style.left = Math.max(4, Math.min(x, window.innerWidth - w - 4)) + 'px';
  m.style.top = Math.max(4, Math.min(y, window.innerHeight - h - 4)) + 'px';
  m.classList.add('visible');
}
function closeMenu() { var m = $('#menu'); m.classList.remove('visible'); m.hidden = true; menuItems = []; menuKind = null; }
function filterMenu(k, x, y) {
  var f = fdef(k);
  function build() {
    var sel = S.filters[k] || [];
    return facetOptions(f).map(function (o) {
      return { label: o.n, right: pad2(o.c), on: sel.indexOf(o.n) >= 0, keep: true, run: function () {
        var a = S.filters[k] || [], i = a.indexOf(o.n);
        if (i >= 0) a.splice(i, 1); else a.push(o.n);
        S.filters[k] = a; S.cursor = -1; renderBrowse();
        showMenu(0, 0, build(), 'filter');
      } };
    });
  }
  showMenu(x, y, build(), 'filter');
}
