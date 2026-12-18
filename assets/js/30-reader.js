/* Reader: empty state, document header, body, outline, backlinks and related. */
var openToken = 0;

function when(ms) { return ms ? ymd(new Date(ms)) : ''; }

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
  if (S.reindexing) fresh = '<span class="readout-item">' + tile('running') + 'Reindexing</span>';
  else if (st === 'current') fresh = '<span class="readout-item ok">' + ic('refresh-cw', 'ic-sm') + 'Indexed' + indexedAgo(doc.freshness.indexed_at) + '</span>';
  else if (st === 'behind') fresh = '<span class="readout-item warn">' + ic('refresh-cw', 'ic-sm') + 'Index behind this file</span>';
  else fresh = '<span class="readout-item warn">' + ic('refresh-cw', 'ic-sm') + 'Not indexed</span>';
  return '<span class="doc-header-extra doc-readout">' + drift + fresh + '</span>';
}

function cellBar(filled, total) {
  var h = '<div class="viz-cell-bar" aria-hidden="true">';
  for (var i = 0; i < total; i++) h += '<span class="viz-cell' + (i < filled ? ' viz-cell-filled' : '') + '"></span>';
  return h + '</div>';
}

function outlineHtml(doc) {
  return '<nav class="outline" aria-label="Outline">' + (doc.outline || []).map(function (o) {
    return '<button class="outline-item' + (o.level === 3 ? ' outline-sub' : '') + '" data-sec="' + esc(o.id) + '">' + ic('chevron-right', 'ic-sm') + '<span>' + esc(o.title) + '</span></button>';
  }).join('') + '</nav>';
}

function docHtml(doc) {
  var d = S.byPath[doc.path] || shapeDoc(doc.entry);
  var body = S.edit ? editorHtml() : '<div class="doc-body">' + doc.html + '</div>' + connectionsHtml(doc);
  return '<div class="doc-layout' + (S.edit ? '' : ' has-outline') + '"><div class="doc-main"><div class="markdown-body">' + docHeaderHtml(doc, d) + body + '</div></div>' +
    (S.edit ? '' : outlineHtml(doc)) + '</div>';
}

function emptyHtml() {
  return '<div class="reader-empty">' + BRAND_WORDMARK + '<div class="home-search" id="home-search"></div><span class="legend"><span class="kbd">Ctrl</span> <span class="kbd">K</span> command bar <span class="kbd">z</span> browse <span class="kbd">g</span> directory <span class="kbd">a</span> apps <span class="kbd">?</span> help</span></div>';
}
function missingHtml(path, message) {
  return '<div class="dir-surface doc-surface" id="surface" data-outline="off"><div class="doc-layout"><div class="doc-main"><div class="doc-missing">' +
    ic('circle-alert', 'ic-lg') + '<p>' + esc(message) + '</p><p class="legend">' + esc(path) + '</p></div></div></div></div>';
}

/* Every reader swap goes through here so the docked search panel is returned before its slot is replaced. */
function setReader(html) {
  undockCb();
  swapReader(html);
  cascade(document.querySelectorAll('#reader > :first-child .dir-folder, #reader > :first-child .dir-item'));
  renderTopbar();
}

function renderReader() {
  if (S.view) { renderView(); return; }
  if (S.browse) { renderBrowse(); return; }
  if (S.dirPath !== null && S.dirData) { renderDirectory(); return; }
  if (!S.doc) { setReader(emptyHtml()); dockCb(); return; }
  setReader('<div class="dir-surface doc-surface" id="surface" data-outline="' + (S.outline ? 'on' : 'off') + '">' + docHtml(S.doc) + '</div>');
  var sf = $('#surface');
  sf.addEventListener('scroll', updateActive);
  decorateBody(sf);
  updateActive();
  if (S.edit) bindEditor();
  watchFreshness();
}

/* Turn each H2 section into a collapsible with its section icon: only the first starts open. */
function foldSections(root) {
  var counts = {};
  $$('.doc-body > section[data-h]', root).forEach(function (s, i) {
    var h2 = s.querySelector(':scope > h2'), body = document.createElement('div');
    if (!h2) return;
    s.classList.add('doc-section');
    h2.classList.add('doc-section-summary');
    body.className = 'section-body doc-section-content';
    while (h2.nextSibling) body.appendChild(h2.nextSibling);
    s.appendChild(body);
    var title = h2.textContent, seen = (counts[title] = (counts[title] || 0) + 1) - 1;
    h2.innerHTML = '<button class="section-toggle" aria-expanded="false">' + ic(sectionIcon(title), 'section-icon') + '<span>' + h2.innerHTML + '</span></button>' +
      '<button class="icon-btn section-copy" data-copy-section="' + seen + '" data-tooltip="Copy section" aria-label="Copy section ' + esc(title) + '">' + ic('copy', 'ic-sm') + '</button>';
    setSection(s, i === 0);
  });
}
/* Copy one section's markdown, as written on disk, to the clipboard. */
function copySection(btn) {
  var title = btn.closest('h2').querySelector('.section-toggle').textContent;
  bridge('copy_section', S.path, title, +btn.getAttribute('data-copy-section')).then(function (r) {
    if (r && r.ok) notify('Copied ' + title, 'success');
    else notify(r && r.chars === 0 ? 'Section is empty' : 'Copy failed', 'error');
  });
}
function setSection(s, open) {
  s.classList.toggle('is-open', open);
  s.toggleAttribute('open', open);
  var b = s.querySelector('.section-toggle');
  if (b) b.setAttribute('aria-expanded', open ? 'true' : 'false');
}

function decorateBody(root) {
  foldSections(root);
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
    if (el && el.getClientRects().length && el.getBoundingClientRect().top - top <= 48) cur = i;
  });
  items.forEach(function (b, i) { b.classList.toggle('is-active', i === cur); });
}

function scrollToId(id) {
  var sf = $('#surface'), el = id && document.getElementById(id);
  if (!sf || !el) return;
  var owner = el.closest('section[data-h]');
  if (owner) setSection(owner, true);
  S.scrolled = id;
  sf.scrollTop += el.getBoundingClientRect().top - sf.getBoundingClientRect().top - 16;
  var target = el.tagName === 'SECTION' ? el : el.parentNode;
  target.classList.remove('hit'); void target.offsetWidth; target.classList.add('hit');
  setTimeout(function () { target.classList.remove('hit'); }, 1000);
}

function openDoc(path, anchor, section) {
  if (editGuard(function () { openDoc(path, anchor, section); })) return Promise.resolve();
  var token = ++openToken;
  closeOverlays();
  clearView();
  return bridge('open_doc', path).then(function (doc) {
    if (token !== openToken) return;
    if (!doc || doc.error) {
      S.doc = null; S.path = null;
      setReader(missingHtml(path, doc ? 'That document could not be opened.' : 'The reader is not connected.'));
      return;
    }
    S.back = S.browse ? 'browse' : S.doc ? S.back : null;
    S.path = doc.path; S.doc = doc; S.seen[doc.path] = Date.now();
    S.browse = false; S.dirPath = null; S.dirData = null; S.scrolled = '';
    renderReader();
    var sf = $('#surface'); if (sf) sf.scrollTop = 0;
    anchor = anchor || (section ? sectionAnchor(doc, section) : null);
    if (anchor) scrollToId(anchor);
    document.title = 'Neuevisor - ' + (S.byPath[doc.path] ? S.byPath[doc.path].title : doc.path);
    saveState();
  });
}

function atHome() { return !!$('#reader > .reader-empty:not(.reader-ghost)'); }

function goHome() { S.back = null; S.browseFrom = null; S.browse = false; closeDoc(); }

/* Esc steps back: doc to the browse page it came from, browse to the folder it came from, else home. */
function closeDoc() {
  if (editGuard(closeDoc)) return;
  if (S.doc && S.back === 'browse') { openBrowse(); return; }
  if (S.browse && S.browseFrom !== null) { var dir = S.browseFrom; S.browseFrom = null; openDir(dir); return; }
  openToken++;
  clearView();
  S.doc = null; S.path = null; S.dirPath = null; S.dirData = null; S.browse = false; S.back = null; S.browseFrom = null;
  renderReader();
  document.title = 'Neuevisor';
  saveState({ doc: '' });
}

function setOutline(on) {
  S.outline = on;
  var sf = $('#surface');
  if (sf) { sf.setAttribute('data-outline', on ? 'on' : 'off'); updateActive(); }
  renderTopbar();
}
