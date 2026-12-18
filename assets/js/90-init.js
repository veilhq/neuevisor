/* Start-up: cursor modules, theme, persisted state, catalog, last document. */
function loadCatalog() { return bridge('list_docs').then(function (list) { setCatalog(list); }); }

function restoreState(st) {
  st = st || {};
  if (typeof st.zoom === 'number' && st.zoom >= 0 && st.zoom < ZOOMS.length) S.zoom = st.zoom;
  S.narrow = !!st.narrow;
  S.seen = st.seen || {};
  applyZoom(); applyWidth();
}

function boot() {
  if (window.HvCursorTrail) window.HvCursorTrail.start(document.body);
  if (window.HvCursorBox) window.HvCursorBox.start(document.body);
  $('#home-btn').innerHTML = BRAND_MARK;
  applyZoom(); applyWidth(); renderReader();
  loadApps().then(function () { if (!S.doc && S.dirPath === null) renderReader(); });
  bridge('get_accent').then(applyAccent);
  ssRestore();
  bridge('views_available').then(function (v) { if (v) S.views = v; });
  bridge('get_ui_state').then(function (st) {
    restoreState(st);
    return loadCatalog().then(function () {
      document.body.classList.add('booted');
      if (st && st.doc && S.byPath[st.doc]) return openDoc(st.doc);
      return null;
    });
  }).then(function () { document.documentElement.setAttribute('data-ready', '1'); });
}

if (window.pywebview && window.pywebview.api) boot();
else window.addEventListener('pywebviewready', boot);
