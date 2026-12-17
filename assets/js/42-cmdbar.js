/* Command bar: Ctrl+K command mode, / search mode, > actions mode, and the jump mode a work ID or file name selects. */
var CB = { open: false, mode: 'command', idx: 0, items: [], label: 'Command', seq: 0, timer: 0, local: null, kw: null, sem: null };
var CB_DEBOUNCE_MS = 140;
var CB_PLACEHOLDER = { search: 'Search docs by keyword', command: 'Jump to an ID, search, or run an action' };

function cbRaw() { return $('#cb-input').value; }
function cbFoot() {
  var k = function (list, label) { return '<span><span class="kbd-seq">' + list.map(function (x) { return '<span class="kbd">' + esc(x) + '</span>'; }).join('') + '</span>' + label + '</span>'; };
  return k(['Up', 'Down'], 'move') + k(['Enter'], 'open') + k(['Esc'], 'close') + k(['>'], 'actions') + k(['/'], 'search') + '<span class="cb-brand">' + BRAND_MARK + '</span>';
}
/* Home search: the live command bar panel docks under the wordmark in search mode and returns to its overlay on leave. */
function cbDocked() { return $('.cb').classList.contains('is-docked'); }
function dockCb() {
  var slot = $('#home-search'), panel = $('.cb');
  if (!slot || cbDocked()) return;
  slot.appendChild(panel);
  panel.classList.add('is-docked');
  CB.mode = 'search'; CB.idx = 0; CB.seq++;
  var inp = $('#cb-input');
  inp.value = ''; inp.placeholder = 'Search docs by meaning or keyword';
  cbInput();
}
function undockCb() {
  if (!cbDocked()) return;
  var panel = $('.cb');
  panel.classList.remove('is-docked', 'has-query');
  $('#cb-overlay').appendChild(panel);
}
function openCb(mode, prefill) {
  if (cbDocked() && mode === 'search' && !prefill) { $('#cb-input').focus(); return; }
  closeOverlays();
  undockCb();
  CB.open = true; CB.mode = mode; CB.idx = 0; CB.local = CB.kw = CB.sem = null; CB.seq++;
  showOverlay($('#cb-overlay'));
  var inp = $('#cb-input');
  inp.value = prefill || '';
  inp.placeholder = CB_PLACEHOLDER[mode] || CB_PLACEHOLDER.command;
  $('#cb-foot').innerHTML = cbFoot();
  cbInput();
  inp.focus();
}
function closeCb() {
  CB.open = false; CB.seq++; clearTimeout(CB.timer);
  $('#cb-input').blur();
  hideOverlay($('#cb-overlay'));
  if (atHome()) dockCb();
}
function cbInput() {
  var inp = $('#cb-input');
  if (CB.mode !== 'search' && inp.value.charAt(0) === '/' ) { CB.mode = 'search'; inp.value = inp.value.slice(1); inp.placeholder = CB_PLACEHOLDER.search; }
  CB.seq++; clearTimeout(CB.timer);
  CB.local = CB.kw = CB.sem = null;
  CB.idx = 0;
  $('.cb').classList.toggle('has-query', !!cbRaw().trim());
  cbRender();
  if (cbRaw().charAt(0) === '>' || !cbRaw().trim()) return;
  var seq = CB.seq;
  CB.timer = setTimeout(function () { cbFetch(seq, cbRaw().trim()); }, CB_DEBOUNCE_MS);
}
function cbRender() {
  cbBuild();
  var html = '', last = null;
  CB.items.forEach(function (it, i) {
    if (it.group !== last && it.kind !== 'none') { html += '<div class="cb-group"><span class="legend">' + esc(it.group) + '</span></div>'; last = it.group; }
    html += cbItemHtml(it, i);
  });
  if (CB.semLoading) html += '<div class="cb-group">' + tile('running', 'tile-md') + '<span class="legend">Semantic - loading</span></div>';
  $('#cb-list').innerHTML = html;
  $('#cb-mode').textContent = CB.label;
  $('#cb-icon').innerHTML = ic(CB.label === 'Jump' ? 'corner-down-left' : CB.label === 'Actions' ? 'command' : 'search');
  var a = $('.cb-item.is-active'); if (a) a.scrollIntoView({ block: 'nearest' });
}
function cbMove(step) {
  var n = CB.items.length, i = CB.idx;
  if (!n) return;
  do { i = Math.max(0, Math.min(n - 1, i + step)); } while (CB.items[i].kind === 'none' && i > 0 && i < n - 1);
  CB.idx = i; cbRender();
}
function cbRun(i) {
  var it = CB.items[i];
  if (it && it.run) it.run();
}
document.addEventListener('DOMContentLoaded', function () {
  var inp = $('#cb-input');
  inp.addEventListener('input', cbInput);
  inp.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); cbMove(e.key === 'ArrowDown' ? 1 : -1); }
    else if (e.key === 'Enter') { e.preventDefault(); cbRun(CB.idx); }
    else if (e.key === 'Escape' && cbDocked()) { e.stopPropagation(); inp.value = ''; cbInput(); inp.blur(); }
    else if (e.key === 'Backspace' && !inp.value && CB.mode === 'search' && !cbDocked()) { CB.mode = 'command'; inp.placeholder = CB_PLACEHOLDER.command; cbInput(); }
  });
});
