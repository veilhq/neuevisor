/* Logs view: pick a log file, read its recent lines, follow new ones, filter by text, double-click to copy. */
var LOG_KEEP = 1000, LOG_SOURCES = [['workspace', 'Workspace'], ['neuevisor', 'Neuevisor']];

function logSize(n) { return n < 1024 ? n + ' B' : n < 1048576 ? Math.round(n / 1024) + ' KB' : (n / 1048576).toFixed(1) + ' MB'; }
function logFilesHtml(sources) {
  var h = '';
  LOG_SOURCES.forEach(function (s) {
    var files = sources[s[0]] || [];
    h += '<div class="log-source"><div class="legend">' + esc(s[1]) + '</div>';
    h += files.length ? files.map(function (f) {
      return '<button class="log-file" data-log-source="' + s[0] + '" data-log-name="' + esc(f.name) + '">' + ic('file-text', 'ic-sm') +
        '<span class="log-file-name">' + esc(f.name) + '</span><span class="log-file-meta">' + logSize(f.size) + ' - ' + esc(f.modified) + '</span></button>';
    }).join('') : '<p class="log-none">No log files.</p>';
    h += '</div>';
  });
  return h;
}
function logLineClass(t) { return /\b(ERROR|CRITICAL)\b/.test(t) ? ' is-error' : /\bWARN(ING)?\b/.test(t) ? ' is-warn' : ''; }
function logLineHtml(t) { return '<div class="log-line' + logLineClass(t) + '">' + esc(t) + '</div>'; }
function logMatches(v, t) { return !v.log.q || t.toLowerCase().indexOf(v.log.q) >= 0; }
function logCount(v) {
  var shown = v.log.lines.filter(function (t) { return logMatches(v, t); }).length, el = $('#log-count');
  if (el) el.innerHTML = '<span class="num">' + pad2(shown) + '</span> of ' + pad2(v.log.lines.length) + ' lines';
}
function logRender(v) {
  var box = $('#log-lines');
  if (!box) return;
  box.innerHTML = v.log.lines.filter(function (t) { return logMatches(v, t); }).map(logLineHtml).join('');
  box.scrollTop = box.scrollHeight;
  logCount(v);
}
function logAppend(v, lines) {
  var box = $('#log-lines');
  if (!box || !lines.length) return;
  var pinned = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  v.log.lines = v.log.lines.concat(lines).slice(-LOG_KEEP);
  box.insertAdjacentHTML('beforeend', lines.filter(function (t) { return logMatches(v, t); }).map(logLineHtml).join(''));
  while (box.childElementCount > LOG_KEEP) box.removeChild(box.firstElementChild);
  if (pinned) box.scrollTop = box.scrollHeight;
  logCount(v);
}
function logTail(v) {
  var L = v.log, source = L.source, name = L.name;
  return bridge('logs_tail', source, name, L.offset).then(function (res) {
    if (!viewLive(v) || L.name !== name || L.source !== source) return;
    if (!res || !res.ok) { $('#log-lines').innerHTML = viewNote('circle-alert', 'That log file is no longer available.'); return; }
    L.offset = res.offset;
    if (res.reset) { L.lines = res.lines.slice(-LOG_KEEP); logRender(v); } else logAppend(v, res.lines);
  });
}
function logChoose(v, source, name) {
  v.log.source = source; v.log.name = name; v.log.offset = null; v.log.lines = [];
  $$('.log-file').forEach(function (b) { b.classList.toggle('is-on', b.getAttribute('data-log-name') === name && b.getAttribute('data-log-source') === source); });
  $('#log-pane').innerHTML = '<div class="log-bar"><label class="browse-q-wrap">' + ic('search', 'ic-sm') +
    '<input class="browse-q" id="log-q" type="text" spellcheck="false" autocomplete="off" placeholder="Filter lines" aria-label="Filter lines" value="' + esc(v.log.q) + '"></label>' +
    '<span class="legend" id="log-count"></span></div><div class="log-lines" id="log-lines" tabindex="0"></div><p class="legend log-hint">Double-click a line to copy it</p>';
  setViewStats(dirStat(esc(name), 'Open'));
  logTail(v);
  viewPoll(function () { logTail(v); }, LOG_POLL_MS);
}
function logsBind(host, v) {
  host.addEventListener('click', function (e) {
    var b = e.target.closest('.log-file');
    if (b) logChoose(v, b.getAttribute('data-log-source'), b.getAttribute('data-log-name'));
  });
  host.addEventListener('input', function (e) {
    if (e.target.id !== 'log-q') return;
    v.log.q = e.target.value.trim().toLowerCase();
    logRender(v);
  });
  host.addEventListener('dblclick', function (e) {
    var line = e.target.closest('.log-line');
    if (line) copyText(line.textContent);
  });
}
function logsMount(host, v) {
  v.log = { source: '', name: '', offset: null, lines: [], q: '' };
  host.innerHTML = viewNote('clock', 'Reading log files...');
  bridge('logs_list').then(function (res) {
    if (!viewLive(v)) return;
    if (!res || !res.ok) { host.innerHTML = viewNote('circle-alert', 'Log files could not be listed.'); return; }
    var count = LOG_SOURCES.reduce(function (n, s) { return n + (res.sources[s[0]] || []).length; }, 0);
    host.innerHTML = '<section class="dir-zone"><div class="dir-zone-label">' + ic('file-text', 'ic-sm') + 'Files<span class="num">' + pad2(count) + '</span></div><div class="log-files">' +
      logFilesHtml(res.sources) + '</div></section><section class="dir-zone"><div class="dir-zone-label">' + ic('align-left', 'ic-sm') + 'Lines</div><div id="log-pane">' +
      viewNote('info', 'Choose a file to read it.') + '</div></section>';
    setViewStats(dirStat(pad2(count), 'Files'));
    logsBind(host, v);
  });
}
VIEWS.logs.mount = logsMount;
