/* Reader: empty state, document header, body, outline, backlinks and related. */
var openToken = 0;

function when(ms) { return ms ? ymd(new Date(ms)) : ''; }

function chipStrip(d, fields) {
  var chips = '';
  if (d.workId) chips += chip(d.workId, 'status-chip-outlined-accent');
  if (d.status) chips += '<span class="doc-status st-' + statusState(d.status) + '">' + tile(statusState(d.status), 'tile-md') + esc(d.status) + '</span>';
  if (fields.kind) chips += chip(fields.kind);
  chips += chip(typeLabel(d.type));
  if (d.project) chips += chip(d.project);
  if (fields.horizon) chips += chip(fields.horizon);
  if (d.scope) chips += chip(d.scope);
  d.tags.slice(0, 3).forEach(function (t) { chips += chip(t); });
  if (d.tags.length > 3) chips += chip('+' + pad2(d.tags.length - 3));
  return chips;
}

function indexedAgo(iso) {
  if (!iso) return '';
  var t = Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : String(iso).replace(' ', 'T') + 'Z');
  return isNaN(t) ? '' : ' ' + (rel(minutesAgo(t)) === 'now' ? 'now' : rel(minutesAgo(t)) + ' ago');
}

function readoutHtml(doc) {
  var drift = doc.drift && doc.drift.count
    ? '<span class="readout-item warn" title="' + esc((doc.drift.items || []).map(function (i) { return i.message; }).join('; ')) + '">' + ic('triangle-alert', 'ic-sm') + 'Drift ' + pad2(doc.drift.count) + '</span>'
    : '<span class="readout-item ok">' + ic('circle-check', 'ic-sm') + 'Structure ok</span>';
  var st = (doc.freshness || {}).state, fresh;
  if (st === 'current') fresh = '<span class="readout-item ok">' + ic('refresh-cw', 'ic-sm') + 'Indexed' + indexedAgo(doc.freshness.indexed_at) + '</span>';
  else if (st === 'behind') fresh = '<span class="readout-item warn">' + ic('refresh-cw', 'ic-sm') + 'Index behind this file</span>';
  else fresh = '<span class="readout-item warn">' + ic('refresh-cw', 'ic-sm') + 'Not indexed</span>';
  return '<div class="doc-readout">' + drift + fresh + '<span class="readout-item">' + ic('file-text', 'ic-sm') + esc(doc.path) + '</span></div>';
}

function cellBar(filled, total) {
  var h = '<div class="viz-cell-bar" aria-hidden="true">';
  for (var i = 0; i < total; i++) h += '<span class="viz-cell' + (i < filled ? ' viz-cell-filled' : '') + '"></span>';
  return h + '</div>';
}
function footRow(entry, right) {
  var d = shapeDoc(entry);
  return '<button class="foot-row" data-open="' + esc(d.path) + '"><span>' + leadHtml(d) + '</span><span class="row-title">' + esc(d.title) + '</span>' + (right || '<span></span>') + '</button>';
}
function footHtml(doc) {
  var bl = doc.backlinks || [], rl = (doc.related || {}).items || [], foot = '';
  if (bl.length) foot += '<div class="foot-head">' + ic('corner-up-left', 'ic-sm') + '<span class="legend">Backlinks</span><span class="legend num">' + pad2(bl.length) + '</span></div>' + bl.map(function (e) { return footRow(e, ''); }).join('');
  if (rl.length) {
    foot += '<div class="foot-head">' + ic('sparkles', 'ic-sm') + '<span class="legend">Related</span><span class="legend num">' + pad2(rl.length) + '</span></div>' +
      rl.map(function (e) { return footRow(e, '<div class="foot-score">' + cellBar(Math.max(1, Math.round((e.score || 0) * 5)), 5) + '</div>'); }).join('');
  }
  return foot ? '<div class="doc-foot">' + foot + '</div>' : '';
}
function outlineHtml(doc) {
  return '<nav class="outline" aria-label="Outline">' + (doc.outline || []).map(function (o) {
    return '<button class="outline-item' + (o.level === 3 ? ' outline-sub' : '') + '" data-sec="' + esc(o.id) + '">' + ic('chevron-right', 'ic-sm') + '<span>' + esc(o.title) + '</span></button>';
  }).join('') + '</nav>';
}

function docHtml(doc) {
  var d = S.byPath[doc.path] || shapeDoc(doc.entry), f = doc.fields || {};
  return '<div class="doc-layout"><div class="doc-main"><h1 class="doc-title">' + esc(d.title) + '</h1>' +
    (d.desc ? '<p class="doc-desc">' + esc(d.desc) + '</p>' : '') +
    '<div class="doc-strip"><div class="doc-chips">' + chipStrip(d, f) + '</div><div class="doc-dates"><span>' + when(d.created) + '</span><span>' + when(d.updated) + '</span></div></div>' +
    readoutHtml(doc) + '<div class="doc-body markdown-body">' + doc.html + '</div>' + footHtml(doc) + '</div>' + outlineHtml(doc) + '</div>';
}

function emptyHtml() {
  return '<div class="reader-empty">' + BRAND_WORDMARK + '<span class="legend"><span class="kbd">z</span> browse</span></div>';
}
function missingHtml(path, message) {
  return '<div class="doc-surface" id="surface" data-outline="off"><div class="doc-layout"><div class="doc-main"><div class="doc-missing">' +
    ic('circle-alert', 'ic-lg') + '<p>' + esc(message) + '</p><p class="legend">' + esc(path) + '</p></div></div></div></div>';
}

function renderReader() {
  var r = $('#reader');
  if (!S.doc) { r.innerHTML = emptyHtml(); return; }
  r.innerHTML = '<div class="doc-surface" id="surface" data-outline="' + (S.outline ? 'on' : 'off') + '">' + docHtml(S.doc) + '</div>';
  var sf = $('#surface');
  sf.addEventListener('scroll', updateActive);
  decorateBody(sf);
  updateActive();
}

function decorateBody(root) {
  $$('.task-box', root).forEach(function (b) {
    var done = b.parentNode.classList.contains('task-done');
    b.outerHTML = ic(done ? 'square-check' : 'square');
  });
  var ADM = { note: 'info', tip: 'sparkles', warning: 'triangle-alert', caution: 'circle-alert', important: 'circle-alert' };
  $$('.admonition', root).forEach(function (a) {
    var kind = (a.className.match(/admonition-(\w+)/g) || ['admonition-note'])[0].replace('admonition-', '');
    var icon = $('.admonition-icon', a);
    if (icon) icon.innerHTML = ic(ADM[kind] || 'info', 'ic-sm');
  });
  renderMermaid(root);
}

function updateActive() {
  var sf = $('#surface');
  if (!sf) return;
  var items = $$('.outline-item', sf), cur = 0, top = sf.getBoundingClientRect().top;
  items.forEach(function (b, i) {
    var el = document.getElementById(b.getAttribute('data-sec'));
    if (el && el.getBoundingClientRect().top - top <= 48) cur = i;
  });
  items.forEach(function (b, i) { b.classList.toggle('is-active', i === cur); });
}

function scrollToId(id) {
  var sf = $('#surface'), el = id && document.getElementById(id);
  if (!sf || !el) return;
  sf.scrollTop += el.getBoundingClientRect().top - sf.getBoundingClientRect().top - 16;
  var target = el.tagName === 'SECTION' ? el : el.parentNode;
  target.classList.remove('hit'); void target.offsetWidth; target.classList.add('hit');
  setTimeout(function () { target.classList.remove('hit'); }, 1000);
}

function openDoc(path, anchor) {
  var token = ++openToken;
  if (S.browse) closeBrowse();
  return bridge('open_doc', path).then(function (doc) {
    if (token !== openToken) return;
    if (!doc || doc.error) {
      S.doc = null; S.path = null;
      $('#reader').innerHTML = missingHtml(path, doc ? 'That document could not be opened.' : 'The reader is not connected.');
      return;
    }
    S.path = doc.path; S.doc = doc; S.seen[doc.path] = Date.now();
    renderReader();
    var sf = $('#surface'); if (sf) sf.scrollTop = 0;
    if (anchor) scrollToId(anchor);
    document.title = 'Neuevisor - ' + (S.byPath[doc.path] ? S.byPath[doc.path].title : doc.path);
    saveState();
  });
}

function closeDoc() {
  openToken++;
  S.doc = null; S.path = null;
  renderReader();
  document.title = 'Neuevisor';
  saveState({ doc: '' });
}

function setOutline(on) {
  S.outline = on;
  var sf = $('#surface');
  if (sf) { sf.setAttribute('data-outline', on ? 'on' : 'off'); updateActive(); }
}
