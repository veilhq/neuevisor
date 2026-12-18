/* Window actions: reindex with a readout, export to HTML, and the delegated clicks for the new views. */
var REINDEX_POLL_MS = 1500, FRESH_POLL_MS = 3000, FRESH_POLL_TRIES = 20, freshWatch = 0;

function refreshReadout() {
  if (!S.doc) return Promise.resolve();
  var path = S.path;
  return bridge('open_doc', path).then(function (doc) {
    if (!doc || doc.error || path !== S.path || !S.doc) return;
    S.doc.freshness = doc.freshness; S.doc.drift = doc.drift;
    var old = $('.doc-readout');
    if (old) old.outerHTML = readoutHtml(S.doc);
  });
}

/* While the open doc's index entry is behind or missing, re-check it until the index catches up. */
function watchFreshness() {
  var token = ++freshWatch, path = S.path, tries = 0;
  function tick() {
    if (token !== freshWatch || !S.doc || S.path !== path || (S.doc.freshness || {}).state === 'current') return;
    if (++tries > FRESH_POLL_TRIES) return;
    setTimeout(function () { if (token === freshWatch) refreshReadout().then(tick); }, FRESH_POLL_MS);
  }
  tick();
}
function setReindexing(on) { S.reindexing = on; var old = $('.doc-readout'); if (old && S.doc) old.outerHTML = readoutHtml(S.doc); }
function startReindex() {
  if (S.reindexing) return;
  bridge('start_reindex').then(function (res) {
    if (!res || !res.started) { notify(res && res.reason === 'running' ? 'A reindex is already running' : 'The index service is offline', 'warn'); return; }
    setReindexing(true);
    pollReindex();
  });
}
function pollReindex() {
  bridge('reindex_progress').then(function (st) {
    if (st && st.running) { setTimeout(pollReindex, REINDEX_POLL_MS); return; }
    setReindexing(false);
    if (st && st.error) notify('Reindex failed', 'error');
    else notify('Reindex done' + (st && st.result && st.result.chunks !== undefined ? ' - ' + pad2(st.result.chunks) + ' chunks' : ''), 'success');
    refreshReadout();
    loadCatalog();
  });
}

function exportDoc() {
  var main = $('.doc-main');
  if (!S.doc || !main) { notify('Open a document to export it', 'info'); return; }
  var clone = main.cloneNode(true);
  $$('.doc-foot, .doc-readout, .section-copy', clone).forEach(function (n) { n.remove(); });
  var css = $$('style').map(function (s) { return s.textContent; }).join('\n');
  var title = (S.byPath[S.path] || { title: S.path }).title;
  bridge('export_doc', title, css, document.documentElement.getAttribute('style') || '', clone.innerHTML).then(function (res) {
    if (!res || res.cancelled) return;
    notify(res.ok ? 'Exported to ' + res.path : 'Export failed', res.ok ? 'success' : 'error');
  });
}

/* Clicks on command bar items, directory rows, the more line and launcher tiles; true when one was handled. */
function extraClick(t, e) {
  var ra = t.closest('[data-row-act]');
  if (ra) { runRowAct(ra.getAttribute('data-row-act'), ra.getAttribute('data-path')); return true; }
  var ci = t.closest('[data-ci]'), dp = t.closest('[data-dir-path]'), db = t.closest('[data-dir-browse]'), ln = t.closest('[data-launch]');
  if (ci) { cbRun(+ci.getAttribute('data-ci')); return true; }
  if (t.id === 'cb-overlay') { closeCb(); return true; }
  if (t.id === 'help-overlay') { closeHelp(); return true; }
  if (ln) { launchApp(ln.getAttribute('data-launch')); return true; }
  if (t.id === 'app-launcher') { setLauncher(false); return true; }
  if (dp) { openDir(dp.getAttribute('data-dir-path')); return true; }
  if (db) { openBrowse({ folder: [db.getAttribute('data-dir-browse')] }); return true; }
  return false;
}
