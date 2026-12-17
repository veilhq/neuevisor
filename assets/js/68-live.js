/* Watcher batches: reload the catalog, then refresh the open doc, browse page or folder in place. */
function liveUpdate(paths) {
  if (!paths || !paths.length) return;
  loadCatalog().then(function () {
    if (S.edit) return;
    if (S.browse) updateBrowse();
    else if (S.dirPath !== null) refreshDir();
    else if (S.doc && paths.indexOf(S.path) >= 0) refreshOpenDoc();
  });
  if (window.HvToast) window.HvToast.show({ variant: 'info', duration: 4000, dedupeKey: 'live-update',
    message: paths.length === 1 ? 'Updated: ' + paths[0] : 'Updated: ' + pad2(paths.length) + ' files' });
}

/* Same view key, so the swap keeps scroll, open sections and skips the entrance. */
function refreshOpenDoc() {
  var path = S.path, token = openToken;
  return bridge('open_doc', path).then(function (doc) {
    if (token !== openToken || path !== S.path || S.edit) return;
    if (!doc || doc.error) { S.doc = null; S.path = null; setReader(missingHtml(path, 'This document was moved or deleted.')); return; }
    var sf = $('#surface'), top = sf ? sf.scrollTop : 0;
    var open = $$('.doc-body > section.is-open').map(function (s) { return s.id; });
    S.doc = doc;
    renderReader();
    $$('.doc-body > section.doc-section').forEach(function (s) { setSection(s, open.indexOf(s.id) >= 0); });
    sf = $('#surface');
    if (sf) { sf.scrollTop = top; updateActive(); }
  });
}

function refreshDir() {
  var path = S.dirPath, token = openToken;
  return bridge('list_directory', path || '').then(function (data) {
    if (token !== openToken || path !== S.dirPath || !data || data.error) return;
    var sf = $('#surface'), top = sf ? sf.scrollTop : 0;
    S.dirData = data;
    renderDirectory();
    sf = $('#surface');
    if (sf) sf.scrollTop = top;
  });
}
