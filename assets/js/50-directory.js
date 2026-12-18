/* Directory pages: crumbs, folder rows that drill down, the newest files, and a line into browse. */
var DIR_FILES = 6;

function dirStat(v, label) { return '<span class="dir-stat"><span class="dir-stat-val">' + v + '</span><span class="dir-stat-label">' + label + '</span></span>'; }
function dirFileHtml(f) {
  var d = S.byPath[f.path] || shapeDoc({ path: f.path, title: f.title, type: f.type, status: f.status }), tags = d.tags.slice(0, 4).map(function (t) { return chip(t); }).join('');
  return '<div class="dir-row"><button class="dir-item" data-open="' + esc(f.path) + '">' + leadHtml(d) + '<span class="dir-item-title">' + esc(f.title) + '</span><span class="dir-item-date">' + when(parseWhen(f.updated)) + '</span>' +
    (d.desc ? '<span class="dir-item-snippet">' + esc(d.desc) + '</span>' : '') + (tags ? '<span class="dir-item-tags">' + tags + '</span>' : '') + '</button>' + rowActionsHtml(f.path) + '</div>';
}
/* Header on the page background: display title, then the description with the stats to its right. */
function dirHeadHtml(p) {
  return '<header class="dir-head"><div class="dir-headings"><h1 class="dir-title is-dir">' + esc(p.name) + '</h1>' +
    '<div class="dir-subrow"><p class="dir-desc">' + esc(p.description || '') + '</p><div class="dir-stats">' + dirStat(pad2(p.count), 'Docs') + dirStat(pad2(p.folders.length), 'Dirs') +
    (p.latest ? dirStat(when(parseWhen(p.latest)), 'Updated') : '') + '</div></div></div></header>';
}
function dirHtml(p) {
  var h = '';
  if (p.folders.length) {
    h += '<section class="dir-zone"><div class="dir-zone-label">' + ic('folder', 'ic-sm') + 'Folders</div><div class="dir-folders">' + p.folders.map(function (f) {
      return '<button class="dir-folder" data-dir-path="' + esc(f.path) + '">' + ic('folder', 'ic-sm') + '<span class="dir-folder-name">' + esc(f.name) + '</span>' +
        '<span class="dir-folder-count">' + pad2(f.count) + ' docs</span><span class="dir-folder-go">' + ic('chevron-right', 'ic-sm') + '</span></button>';
    }).join('') + '</div></section>';
  }
  if (p.files.length) {
    h += '<section class="dir-zone"><div class="dir-zone-label">' + ic('file-text', 'ic-sm') + 'Files<span class="num">' + pad2(p.direct) + '</span></div><div class="dir-items">' + p.files.map(dirFileHtml).join('') +
      (p.more ? '<button class="dir-more" data-dir-browse="' + esc(p.path) + '">' + pad2(p.more) + ' more - open in browse' + ic('arrow-up-right', 'ic-sm') + '</button>' : '') + '</div></section>';
  }
  return h;
}
function renderDirectory() {
  setReader('<div class="dir-view">' + dirHeadHtml(S.dirData) +
    '<div class="dir-surface doc-surface" id="surface" data-outline="off"><div class="doc-layout"><div class="doc-main">' + dirHtml(S.dirData) + '</div></div></div></div>');
}
function openDir(path) {
  if (editGuard(function () { openDir(path); })) return Promise.resolve();
  closeOverlays();
  clearView();
  var token = ++openToken;
  return bridge('list_directory', path || '').then(function (data) {
    if (token !== openToken || !data) return;
    if (data.error) { notify('That folder has no documents', 'warn'); return; }
    S.dirPath = data.path; S.dirData = data; S.doc = null; S.path = null; S.browse = false; S.back = null;
    renderDirectory();
    document.title = 'Neuevisor - ' + data.name;
    saveState({ doc: '' });
  });
}
function dirUp() {
  var p = S.dirPath || '';
  if (p) openDir(p.indexOf('/') < 0 ? '' : p.slice(0, p.lastIndexOf('/')));
}
