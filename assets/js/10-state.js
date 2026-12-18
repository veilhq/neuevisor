/* Shell state: the catalog, view state and what is persisted through the bridge. */
var ZOOMS = [0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
var RECENT_MAX = 5;
var S = {
  docs: [], byPath: {}, path: null, doc: null, browse: false, outline: false, narrow: false, zoom: 2,
  filters: {}, cursor: -1, vis: [], seen: {}, loading: 0,
  sort: 'updated', browseQ: '', facetMore: {}, back: null, browseFrom: null, shown: 0,
  dirPath: null, dirData: null, apps: [], reindexing: false, scrolled: '', edit: null,
  view: null, views: { roadmap: false, range: [], logs: true }
};

function parseWhen(s) { var t = s ? Date.parse(s) : NaN; return isNaN(t) ? 0 : t; }
function minutesAgo(ms) { return ms ? Math.max(0, (Date.now() - ms) / 60000) : 1e9; }

function shapeDoc(e) {
  var upd = parseWhen(e.updated) || parseWhen(e.created);
  var scope = e.doc_type && e.doc_type.indexOf('|') < 0 ? e.doc_type : '';
  return { path: e.path, title: e.title || e.path, desc: e.description || '', type: e.type || 'document', tags: e.tags || [],
    status: e.status && e.status.indexOf('|') < 0 ? e.status : '', project: e.project || '', workId: e.work_id || '',
    scope: scope, folder: e.directory || '', created: parseWhen(e.created), updated: upd, m: minutesAgo(upd) };
}

function setCatalog(list) {
  S.docs = (list || []).filter(function (e) { return e.type !== 'template'; }).map(shapeDoc);
  S.byPath = {};
  S.docs.forEach(function (d) { S.byPath[d.path] = d; });
}

function seenMinutes(d) { return S.seen[d.path] ? minutesAgo(S.seen[d.path]) : 1e9; }

function saveState(extra) {
  var v = { zoom: S.zoom, narrow: S.narrow, seen: S.seen };
  if (S.path) v.doc = S.path;
  Object.keys(extra || {}).forEach(function (k) { v[k] = extra[k]; });
  bridge('set_ui_state', v);
}

function applyZoom() {
  var z = ZOOMS[S.zoom];
  document.documentElement.style.fontSize = (14 * z) + 'px';
  document.documentElement.style.setProperty('--mono-step', Math.max(1, Math.round(z)));
}

function applyWidth() { document.documentElement.setAttribute('data-width', S.narrow ? 'narrow' : 'full'); }

function setZoom(i) {
  S.zoom = Math.max(0, Math.min(ZOOMS.length - 1, i));
  applyZoom(); saveState();
}
