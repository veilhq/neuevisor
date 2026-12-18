/* Topbar: home mark, the path of the open doc or folder, and icon actions. Hidden on the empty reader. */
var TOPBAR_ACTS = ['outline', 'command-bar', 'apps'];

function topbarCrumb(path, label, aria) {
  return '<button class="topbar-crumb" data-dir-path="' + esc(path) + '"' + (aria ? ' aria-label="' + aria + '" data-tooltip="' + aria + '"' : '') + '>' + label + '</button>';
}
function topbarCrumbs() {
  if (S.view) return '<span class="topbar-here">' + esc(VIEWS[S.view.id].title) + '</span>';
  var path = S.doc ? S.path : S.dirPath, sep = '<span class="topbar-sep">' + ic('chevron-right', 'ic-sm') + '</span>';
  if (S.browse) return '<span class="topbar-here">Browse</span>';
  if (path === null || path === undefined) return '';
  var parts = path.split('/').filter(Boolean), here = null;
  if (S.doc) { parts.pop(); here = S.byPath[path] ? S.byPath[path].title : path; } else here = parts.pop() || null;
  var h = topbarCrumb('', ic('folder', 'ic-sm'), 'Directory');
  parts.forEach(function (p, i) { h += sep + topbarCrumb(parts.slice(0, i + 1).join('/'), esc(p)); });
  return h + (here ? sep + '<span class="topbar-here">' + esc(here) + '</span>' : '');
}
function topbarActs() {
  return TOPBAR_ACTS.filter(function (id) { return id !== 'outline' || S.doc; }).map(function (id) {
    var a = actById(id), tip = esc(a.label + ' - ' + a.keys[0]);
    return '<button class="icon-btn' + (id === 'outline' && S.outline ? ' is-on' : '') + '" data-act="' + id + '" data-tooltip="' + tip + '" aria-label="' + esc(a.label) + '">' + ic(a.icon) + '</button>';
  }).join('');
}
function renderTopbar() {
  var bar = $('#topbar');
  bar.hidden = atHome();
  if (bar.hidden) return;
  $('#topbar-crumbs').innerHTML = topbarCrumbs();
  $('#topbar-actions').innerHTML = topbarActs();
}
