/* r: reload the doc list, start a search reindex, and swap in a rebuilt page behind the splash. */
var refreshing = false;

function fullRefresh() {
  if (refreshing) return;
  refreshing = true;
  saveState();
  coverWithSplash(function () {
    bridge('full_refresh').then(function (res) {
      if (res && res.ok) return;
      refreshing = false;
      notify('Refresh failed' + (res && res.error ? ': ' + res.error : ''), 'error');
      liftSplash();
    });
  });
}

/* A page swapped in by a refresh picks up the reindex it started. */
window.addEventListener('pywebviewready', function () {
  bridge('reindex_progress').then(function (st) {
    if (st && st.running && !S.reindexing) { setReindexing(true); pollReindex(); }
  });
});
