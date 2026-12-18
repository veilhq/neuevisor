/* Browse page: header, facet rail, title filter and sort, then the full list loaded in batches as it scrolls. */
var BROWSE_BATCH = 120;
var browseObserver = null;

function facetHtml(f) {
  var opts = facetOptions(f);
  if (!opts.length) return '';
  var open = S.facetMore[f.k], shown = open || f.fixed ? opts : opts.filter(function (o, i) { return i < FACET_TOP || o.on; });
  var h = '<section class="facet"><div class="dir-zone-label">' + esc(f.label) + '</div><div class="facet-opts">' + shown.map(function (o) {
    return '<button class="facet-opt' + (o.on ? ' is-on' : '') + '" data-facet="' + f.k + '" data-val="' + esc(o.n) + '" aria-pressed="' + o.on + '">' +
      '<span class="facet-check">' + (o.on ? ic('check', 'ic-sm') : '') + '</span><span class="facet-name">' + esc(o.n) + '</span><span class="facet-count num">' + pad2(o.c) + '</span></button>';
  }).join('');
  if (opts.length > shown.length || open) h += '<button class="facet-more" data-facet-more="' + f.k + '">' + (open ? 'Show fewer' : pad2(opts.length - shown.length) + ' more') + '</button>';
  return h + '</div></section>';
}
function activeHtml() {
  var chips = [];
  FILTERS.forEach(function (f) {
    (S.filters[f.k] || []).forEach(function (v) {
      chips.push('<button class="status-chip status-chip-outlined-accent browse-active-chip" data-unfilter="' + f.k + '" data-val="' + esc(v) + '" aria-label="Remove ' + esc(f.label + ' ' + v) + '">' +
        '<span class="legend">' + esc(f.label) + '</span> ' + esc(v) + ic('x', 'ic-sm') + '</button>');
    });
  });
  return chips.length ? chips.join('') + '<button class="browse-clear legend" id="clear-btn">Clear all</button>' : '';
}
function sortHtml() {
  var i = Math.max(0, SORTS.indexOf(sortDef()));
  return '<div class="segmented browse-sort" role="group" aria-label="Sort" style="--segment-count: ' + SORTS.length + '; --segment-index: ' + i + '">' + SORTS.map(function (s) {
    return '<button class="segmented-option" data-sort="' + s.k + '" aria-pressed="' + (s.k === S.sort) + '">' + s.label + '</button>';
  }).join('') + '</div>';
}
function browseHeadStats(n) {
  return dirStat(pad2(n), 'Shown') + dirStat(pad2(S.docs.length), 'Docs') + dirStat(pad2(filterCount()), 'Filters');
}
function renderBrowse() {
  setReader('<div class="dir-view browse-view"><header class="dir-head"><div class="dir-headings"><h1 class="dir-title is-dir">Browse</h1>' +
    '<div class="dir-subrow"><p class="dir-desc">Every document, narrowed by facet. Counts update as filters stack.</p><div class="dir-stats" id="browse-stats"></div></div></div></header>' +
    '<div class="dir-surface doc-surface" id="surface" data-outline="off"><div class="browse-layout">' +
    '<aside class="facet-rail" id="facet-rail" aria-label="Filters"></aside><div class="browse-main">' +
    '<div class="browse-bar"><label class="browse-q-wrap">' + ic('search', 'ic-sm') + '<input class="browse-q" id="browse-q" type="text" spellcheck="false" autocomplete="off" placeholder="Filter by title or ID" aria-label="Filter by title or ID"></label>' +
    '<span id="browse-sort"></span></div><div class="browse-active" id="browse-active"></div>' +
    '<div class="browse-list" id="browse-scroll" role="listbox" aria-label="Docs"></div></div></div></div></div>');
  $('#browse-q').value = S.browseQ || '';
  $('#browse-q').addEventListener('input', function (e) { S.browseQ = e.target.value; updateBrowse(); });
  $('#browse-q').addEventListener('keydown', browseInputKey);
  updateBrowse();
}
/* Redraws everything but the input, so typing keeps focus. */
function updateBrowse() {
  if (!S.browse || !$('#browse-scroll')) return;
  var docs = filtered(), prev = S.vis.join('\n');
  S.vis = docs.map(function (d) { return d.path; });
  S.shown = 0;
  var list = $('#browse-scroll');
  list.classList.toggle('is-refiltered', $('#reader').classList.contains('is-settled') && S.vis.join('\n') !== prev);
  if (S.cursor >= S.vis.length) S.cursor = S.vis.length - 1;
  $('#browse-stats').innerHTML = browseHeadStats(docs.length);
  $('#facet-rail').innerHTML = FILTERS.map(facetHtml).join('');
  if (!$('#browse-sort .segmented')) $('#browse-sort').innerHTML = sortHtml();
  $('#browse-active').innerHTML = activeHtml();
  $('#browse-active').hidden = !filterCount();
  $('#browse-scroll').innerHTML = docs.length ? '<div id="browse-sentinel" class="browse-sentinel"></div>' : '<div class="list-empty">No docs match these filters.</div>';
  appendRows();
  watchSentinel();
}
function appendRows() {
  var sentinel = $('#browse-sentinel');
  if (!sentinel || S.shown >= S.vis.length) return false;
  var age = sortDef().age, end = Math.min(S.vis.length, S.shown + BROWSE_BATCH), html = '';
  for (var i = S.shown; i < end; i++) { var d = S.byPath[S.vis[i]]; html += rowHtml(d, age(d)); }
  sentinel.insertAdjacentHTML('beforebegin', html);
  if (!S.shown) cascade($('#browse-scroll').querySelectorAll('.row'));
  else Array.prototype.slice.call($('#browse-scroll').querySelectorAll('.row'), S.shown).forEach(function (n) { n.style.setProperty('--i', 0); });
  S.shown = end;
  sentinel.hidden = S.shown >= S.vis.length;
  return true;
}
function watchSentinel() {
  if (browseObserver) browseObserver.disconnect();
  var sentinel = $('#browse-sentinel');
  if (!sentinel || !window.IntersectionObserver) return;
  browseObserver = new IntersectionObserver(function (es) { if (es[0].isIntersecting) appendRows(); }, { root: $('#surface'), rootMargin: '600px' });
  browseObserver.observe(sentinel);
}
function setCursor(i, focus) {
  S.cursor = i;
  $$('.row.is-cursor').forEach(function (r) { r.classList.remove('is-cursor'); });
  while (i >= S.shown && appendRows()) { /* load rows up to the cursor */ }
  var p = S.vis[i], row = p && $('#browse-scroll .row[data-row="' + p.replace(/"/g, '\\"') + '"]');
  if (!row) return;
  row.classList.add('is-cursor');
  if (focus) row.focus({ preventScroll: true });
  row.scrollIntoView({ block: 'nearest' });
}
function browseInputKey(e) {
  if (e.key === 'ArrowDown') { e.preventDefault(); if (S.vis.length) setCursor(Math.max(0, S.cursor), true); }
  else if (e.key === 'Enter') { e.preventDefault(); var p = S.vis[Math.max(0, S.cursor)]; if (p) openDoc(p); }
  else if (e.key === 'Escape' && e.target.value) { e.preventDefault(); e.stopPropagation(); e.target.value = ''; S.browseQ = ''; updateBrowse(); }
}
/* Returning from a doc keeps the filters and puts the cursor back on that doc. */
function openBrowse(filters) {
  if (editGuard(function () { openBrowse(filters); })) return;
  closeOverlays();
  clearView();
  openToken++;
  var from = S.back === 'browse' ? S.path : null;
  if (!from) S.browseFrom = S.dirPath;
  if (filters) { S.filters = filters; S.browseQ = ''; }
  S.browse = true; S.back = null; S.doc = null; S.path = null; S.dirPath = null; S.dirData = null; S.cursor = -1;
  renderBrowse();
  if (S.vis.length) setCursor(Math.max(0, S.vis.indexOf(from)), false);
  document.title = 'Neuevisor - Browse';
  saveState({ doc: '' });
  loadCatalog().then(function () { if (S.browse) updateBrowse(); });
}
function closeBrowse() { S.back = null; closeDoc(); }
function browseClick(t) {
  var fo = t.closest('[data-facet]'), fm = t.closest('[data-facet-more]'), so = t.closest('[data-sort]'), un = t.closest('[data-unfilter]');
  if (fo) { toggleFilter(fo.getAttribute('data-facet'), fo.getAttribute('data-val')); S.cursor = -1; updateBrowse(); return true; }
  if (un) { toggleFilter(un.getAttribute('data-unfilter'), un.getAttribute('data-val')); updateBrowse(); return true; }
  if (fm) { var k = fm.getAttribute('data-facet-more'); S.facetMore[k] = !S.facetMore[k]; $('#facet-rail').innerHTML = FILTERS.map(facetHtml).join(''); return true; }
  if (so) {
    S.sort = so.getAttribute('data-sort'); S.cursor = -1;
    so.parentNode.style.setProperty('--segment-index', SORTS.indexOf(sortDef()));
    $$('[data-sort]').forEach(function (b) { b.setAttribute('aria-pressed', b === so ? 'true' : 'false'); });
    updateBrowse(); return true;
  }
  if (t.closest('#clear-btn')) { S.filters = {}; S.cursor = -1; updateBrowse(); return true; }
  return false;
}
