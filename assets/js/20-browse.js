/* Browse filtering: facets with live counts, the title filter, sorts and the list rows. */
var FACET_TOP = 6;
function recencyVals(d) {
  var v = [];
  if (d.m <= 1440) v.push('Today');
  if (d.m <= 10080) v.push('7 days');
  if (d.m <= 43200) v.push('30 days');
  return v;
}
var FILTERS = [
  { k: 'type', label: 'Type', get: function (d) { return [typeLabel(d.type)]; } },
  { k: 'status', label: 'Status', get: function (d) { return d.status ? [d.status] : []; } },
  { k: 'project', label: 'Project', get: function (d) { return d.project ? [d.project] : []; } },
  { k: 'recency', label: 'Updated', get: recencyVals, fixed: ['Today', '7 days', '30 days'] },
  { k: 'tag', label: 'Tag', get: function (d) { return d.tags; } },
  { k: 'folder', label: 'Folder', get: function (d) { return d.folder ? [d.folder] : []; } },
  { k: 'scope', label: 'Scope', get: function (d) { return d.scope ? [d.scope] : []; } }
];
var SORTS = [
  { k: 'updated', label: 'Updated', cmp: function (a, b) { return a.m - b.m; }, age: function (d) { return d.m; } },
  { k: 'created', label: 'Created', cmp: function (a, b) { return b.created - a.created; }, age: function (d) { return minutesAgo(d.created); } },
  { k: 'viewed', label: 'Viewed', cmp: function (a, b) { return seenMinutes(a) - seenMinutes(b) || a.m - b.m; }, age: function (d) { return seenMinutes(d); } },
  { k: 'title', label: 'Title', cmp: function (a, b) { return a.title.localeCompare(b.title); }, age: function (d) { return d.m; } }
];
function fdef(k) { return FILTERS.filter(function (f) { return f.k === k; })[0]; }
function sortDef() { return SORTS.filter(function (s) { return s.k === S.sort; })[0] || SORTS[0]; }
function matchesQuery(d) {
  var ts = terms(S.browseQ || ''), hay = (d.title + ' ' + d.workId).toLowerCase();
  return ts.every(function (t) { return hay.indexOf(t) >= 0; });
}
function passes(d, skip) {
  return matchesQuery(d) && FILTERS.every(function (f) {
    var sel = S.filters[f.k];
    if (f.k === skip || !sel || !sel.length) return true;
    var vals = f.get(d);
    return sel.some(function (s) { return vals.indexOf(s) >= 0; });
  });
}
function filtered() { return S.docs.filter(function (d) { return passes(d); }).sort(sortDef().cmp); }
/* Values of one facet with counts under every other active filter; selected values always stay listed. */
function facetOptions(f) {
  var counts = {}, sel = S.filters[f.k] || [];
  S.docs.forEach(function (d) { if (passes(d, f.k)) f.get(d).forEach(function (v) { counts[v] = (counts[v] || 0) + 1; }); });
  var names = f.fixed ? f.fixed.slice() : Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a] || a.localeCompare(b); });
  names = names.filter(function (n) { return counts[n] || sel.indexOf(n) >= 0; });
  sel.forEach(function (s) { if (names.indexOf(s) < 0) names.push(s); });
  return names.map(function (n) { return { n: n, c: counts[n] || 0, on: sel.indexOf(n) >= 0 }; });
}
function filterCount() { return FILTERS.reduce(function (n, f) { return n + (S.filters[f.k] || []).length; }, 0); }
function filterActive() { return filterCount() > 0 || !!S.browseQ; }
function toggleFilter(k, v) {
  var a = (S.filters[k] || []).slice(), i = a.indexOf(v);
  if (i >= 0) a.splice(i, 1); else a.push(v);
  S.filters[k] = a;
}

function leadHtml(d) {
  return d.status ? tile(statusState(d.status), 'tile-md') : '<span class="row-lead">' + ic(typeIcon(d.type), 'ic-sm') + '</span>';
}
function rowHtml(d, minutes) {
  var ts = terms(S.browseQ || '');
  var idTxt = d.workId ? '<span class="row-id">' + hl(d.workId, ts) + '</span>' : '';
  var meta = [idTxt, esc(typeLabel(d.type).toLowerCase()), esc(d.project)].filter(Boolean).join('<span> - </span>');
  var open = d.path === S.path ? ' is-open' : '';
  var cur = S.vis[S.cursor] === d.path ? ' is-cursor' : '';
  return '<div class="row' + open + cur + '" role="option" tabindex="0" data-open="' + esc(d.path) + '" data-row="' + esc(d.path) + '">' +
    '<span>' + leadHtml(d) + '</span><div class="row-text"><div class="row-title">' + hl(d.title, ts) + '</div><div class="row-meta">' + meta + '</div></div>' +
    '<div class="row-side"><span class="row-time">' + (minutes >= 1e9 ? '' : rel(minutes)) + '</span></div></div>';
}

/* ===== Context menu (shared) ===== */
var menuItems = [];
function closeMenu() { var m = $('#menu'); m.classList.remove('visible'); m.hidden = true; menuItems = []; }
