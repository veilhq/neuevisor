/* Shared helpers, label maps and the bridge wrapper. */
function $(s, r) { return (r || document).querySelector(s); }
function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function pad2(n) { return n < 10 ? '0' + n : '' + n; }
function ic(n, c) { return '<svg class="ic ' + (c || '') + '" viewBox="0 0 256 256" aria-hidden="true">' + (ICONS[n] || '') + '</svg>'; }
function tile(state, cls) { return '<span class="glyph-tile glyph-state-' + state + ' ' + (cls || '') + '" aria-hidden="true"></span>'; }
function chip(txt, cls) { return '<span class="status-chip ' + (cls || 'status-chip-outlined-muted') + '">' + esc(txt) + '</span>'; }
function ymd(date) { return date.getFullYear() + '-' + pad2(date.getMonth() + 1) + '-' + pad2(date.getDate()); }
function rel(m) { return m < 1 ? 'now' : m < 60 ? Math.floor(m) + 'm' : m < 1440 ? Math.floor(m / 60) + 'h' : Math.floor(m / 1440) + 'd'; }

var TYPE_LABEL = {
  'work-item': 'Work item', idea: 'Idea', research: 'Research', context: 'Context', pattern: 'Pattern', analysis: 'Analysis',
  note: 'Note', goal: 'Goal', reference: 'Reference', external: 'External', document: 'Document'
};
var TYPE_ICON = {
  'work-item': 'clipboard-list', idea: 'lightbulb', research: 'flask', context: 'book-open', pattern: 'layers', analysis: 'chart',
  note: 'notebook-pen', goal: 'activity', reference: 'link', external: 'arrow-up-right', document: 'file-text'
};
var STATUS_STATE = {
  Planned: 'idle', Proposed: 'idle', Idea: 'idle', Exploration: 'idle', Backlog: 'idle',
  'In Progress': 'running', Exploring: 'running', Active: 'running', Accepted: 'running',
  Blocked: 'error',
  Done: 'done', Shipped: 'done', Complete: 'done', Completed: 'done', Approved: 'done'
};
function statusState(s) { return STATUS_STATE[s] || 'idle'; }
function typeLabel(t) { return TYPE_LABEL[t] || 'Document'; }
function typeIcon(t) { return TYPE_ICON[t] || 'file-text'; }

/* One call path to the Python bridge; resolves null when the bridge is absent or throws. */
function bridge(method) {
  var args = Array.prototype.slice.call(arguments, 1);
  if (!window.pywebview || !window.pywebview.api || !window.pywebview.api[method]) return Promise.resolve(null);
  return window.pywebview.api[method].apply(null, args).catch(function () { return null; });
}

function notify(message, variant) {
  if (window.HvToast) window.HvToast.show({ variant: variant || 'info', message: message, duration: 4000 });
}
