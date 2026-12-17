/* Document header, section icons and the connections panels, in the shared HyperKit document markup. */
var SECTION_ICONS = {
  'overview': 'eye', 'design': 'compass-tool', 'design details': 'compass-tool', 'tasks': 'square-check',
  'acceptance criteria': 'clipboard-check', 'implementation notes': 'wrench', 'implementation': 'wrench',
  'pr notes': 'git-pull-request', 'related': 'link', 'problem': 'triangle-alert', 'concept': 'lightbulb',
  'open questions': 'circle-help', 'key questions': 'circle-help', 'summary': 'file-text', 'findings': 'search',
  'risk summary': 'shield', 'next steps': 'arrow-right', 'next': 'arrow-right', 'references': 'book-open',
  'reference links': 'book-open', 'sources': 'bookmarks', 'considerations': 'scale', 'examples in codebase': 'code',
  'proposed approach': 'route', 'rough solution plan': 'route', 'purpose': 'target', 'best practices': 'star',
  'overall assessment': 'chart', 'review history': 'history', 'positive notes': 'circle-check',
  'maintainability concerns': 'activity', 'suggestions': 'sparkles', 'reviewer status': 'users',
  'pattern overview': 'layers', 'key patterns': 'layers', 'directory structure': 'folder-tree', 'information': 'info',
  'what users will see': 'eye', 'deploy prerequisites': 'clipboard-list', 'shipping in this release': 'box'
};
var TITLE_TAGS_SHOWN = 1;

function sectionIcon(title) { return SECTION_ICONS[String(title).trim().toLowerCase()] || 'hash'; }
function initials(name) { return String(name).split(/\s+/).filter(Boolean).slice(0, 2).map(function (w) { return w.charAt(0).toUpperCase(); }).join(''); }

function titleRowHtml(d) {
  var label = d.workId ? '<span class="doc-header-wi-label">(' + esc(d.workId) + ')</span> ' : '', tags = '';
  d.tags.slice(0, TITLE_TAGS_SHOWN).forEach(function (t) { tags += '<span class="doc-title-tag">' + esc(t) + '</span>'; });
  if (d.tags.length > TITLE_TAGS_SHOWN) tags += '<span class="doc-title-tag doc-title-tag-more" title="' + esc(d.tags.slice(TITLE_TAGS_SHOWN).join(', ')) + '">+' + (d.tags.length - TITLE_TAGS_SHOWN) + '</span>';
  return '<div class="doc-title-row"><h1>' + label + esc(d.title) + '</h1>' + (tags ? '<div class="doc-title-tags">' + tags + '</div>' : '') + '</div>';
}

function headerChips(d, f) {
  var chips = '', hz = (f.horizon || '').toLowerCase();
  if (d.workId) chips += chip(d.workId, 'status-chip-filled doc-header-chip doc-header-chip-wi');
  if (d.status) {
    var active = /progress|discussion/i.test(d.status);
    chips += chip(d.status, (active ? 'status-chip-filled' : 'status-chip-outlined-muted') + ' doc-header-chip doc-header-chip-status');
  }
  if (f.assignee) chips += '<span class="status-chip status-chip-outlined-muted doc-header-chip doc-header-chip-assignee" title="' + esc(f.assignee) + '">' + esc(initials(f.assignee)) + '</span>';
  if (hz && hz !== 'backlog') chips += chip(f.horizon, (hz === 'sprint' ? 'status-chip-filled' : 'status-chip-outlined-accent') + ' doc-header-chip doc-header-chip-horizon');
  return chips;
}
function headerDate(label, value) {
  return value ? '<span class="doc-header-date"><span class="doc-header-date-label">' + label + '</span><span class="doc-header-date-value">' + esc(value) + '</span></span>' : '';
}
function headerExtra(key, value) {
  return value ? '<span class="doc-header-extra"><span class="doc-header-extra-key">' + key + '</span><span class="doc-header-extra-val">' + esc(value) + '</span></span>' : '';
}
function headerStripHtml(doc, d, f) {
  return '<div class="doc-header-strip"><div class="doc-header-chips">' + headerChips(d, f) + '</div>' +
    '<div class="doc-header-dates">' + headerDate('Updated', when(d.updated)) + headerDate('Created', when(d.created)) + headerDate('Type', typeLabel(d.type)) + '</div>' +
    '<div class="doc-header-extras">' + headerExtra('Kind', f.kind) + headerExtra('Feature', f.feature) + headerExtra('Project', d.project) + headerExtra('Scope', d.scope) + readoutHtml(doc) + '</div></div>';
}
function docHeaderHtml(doc, d) {
  var f = doc.fields || {};
  return titleRowHtml(d) + (d.desc ? '<p>' + esc(d.desc) + '</p>' : '') + headerStripHtml(doc, d, f);
}

function linkItem(entry, icon) {
  var d = shapeDoc(entry);
  return '<li><button class="backlink-open" data-open="' + esc(d.path) + '">' + ic(icon, 'backlink-icon') + esc(d.title) + '</button><span class="backlink-path">' + esc(d.path) + '</span></li>';
}
function connectionsHtml(doc) {
  var bl = doc.backlinks || [], rl = (doc.related || {}).items || [], h = '';
  if (bl.length) h += '<section class="connections-section"><h2>' + ic('network', 'section-icon') + 'Connections</h2><div class="connections-group"><div class="connections-group-label">' + ic('link', 'backlink-icon') + 'Referenced by</div><ul class="backlinks-list">' + bl.map(function (e) { return linkItem(e, 'arrow-right'); }).join('') + '</ul></div></section>';
  if (rl.length) h += '<section class="backlinks-section"><h2>' + ic('sparkles', 'section-icon') + 'Related by content</h2><ul class="backlinks-list">' + rl.map(function (e) { return linkItem(e, 'file-text'); }).join('') + '</ul></section>';
  return h ? '<div class="doc-foot">' + h + '</div>' : '';
}
