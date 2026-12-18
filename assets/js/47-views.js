/* Views: Roadmap, Range, Logs and Settings open in the reader like a doc; each has a title, a mount function and optional polling. */
var RANGE_POLL_MS = 30000, LOG_POLL_MS = 2000;
var VIEWS = {
  roadmap: { title: 'Roadmap', desc: 'Lanes, phases, milestones and open gates from the roadmap docs.', mount: null },
  range: { title: 'Range', desc: 'Live range activity from the portal.', mount: null },
  logs: { title: 'Logs', desc: 'Recent lines from the workspace and Neuevisor log files.', mount: null },
  settings: { title: 'Settings', desc: 'The visor service, the theme and the screensaver.', mount: null }
};

function viewLive(v) { return !!v && S.view === v && v.token === openToken; }
function clearView() {
  if (!S.view) return;
  clearInterval(S.view.timer);
  S.view = null;
}
/* Run fn on an interval for as long as this view stays open. */
function viewPoll(fn, ms) {
  var v = S.view;
  if (!v) return;
  clearInterval(v.timer);
  v.timer = setInterval(function () {
    if (!viewLive(v)) { clearInterval(v.timer); return; }
    fn();
  }, ms);
}
function setViewStats(html) { var el = $('#view-stats'); if (el) el.innerHTML = html; }
function viewNote(icon, text) { return '<p class="view-note">' + ic(icon, 'ic-sm') + '<span>' + esc(text) + '</span></p>'; }

function viewHeadHtml(def) {
  return '<header class="dir-head"><div class="dir-headings"><h1 class="dir-title">' + esc(def.title) + '</h1>' +
    '<div class="dir-subrow"><p class="dir-desc">' + esc(def.desc) + '</p><div class="dir-stats" id="view-stats"></div></div></div></header>';
}
function renderView() {
  var v = S.view, def = VIEWS[v.id];
  clearInterval(v.timer);
  setReader('<div class="dir-view view-' + v.id + '">' + viewHeadHtml(def) +
    '<div class="dir-surface doc-surface" id="surface" data-outline="off"><div class="doc-layout"><div class="doc-main" id="view-main"></div></div></div></div>');
  def.mount($('#view-main'), v);
}
function openView(id) {
  if (editGuard(function () { openView(id); })) return;
  closeOverlays();
  clearView();
  S.view = { id: id, token: ++openToken, timer: 0 };
  S.browse = false; S.doc = null; S.path = null; S.dirPath = null; S.dirData = null; S.back = null; S.browseFrom = null;
  renderView();
  document.title = 'Neuevisor - ' + VIEWS[id].title;
  saveState({ doc: '' });
}
