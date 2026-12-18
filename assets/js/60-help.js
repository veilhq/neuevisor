/* The ? overlay: every registry action with its keys, grouped, plus the keys that are not actions. */
var NAV_KEYS = [['Move in a list', ['Up', 'Down']], ['Open the selected row', ['Enter']], ['Close an overlay', ['Esc']], ['Up one folder', ['Backspace']]];
function helpRow(label, keys) { return '<div class="help-row"><span>' + esc(label) + '</span><span class="keys">' + keys + '</span></div>'; }
function rawKeys(list) { return '<span class="kbd-seq">' + list.map(function (k) { return '<span class="kbd">' + esc(k) + '</span>'; }).join('') + '</span>'; }
function helpHtml() {
  var groups = {}, order = [], h = '';
  visibleActions().forEach(function (a) {
    if (!a.keys.length && a.group !== 'Views') return;
    if (!groups[a.group]) { groups[a.group] = []; order.push(a.group); }
    groups[a.group].push(a);
  });
  order.forEach(function (g) {
    h += '<div class="help-sect legend">' + esc(g) + '</div>';
    groups[g].forEach(function (a) { h += helpRow(a.label, a.keys.map(function (k) { return rawKeys(keyParts(k)); }).join('')); });
  });
  h += '<div class="help-sect legend">Command bar</div>' + helpRow('Jump by work ID or file name', rawKeys(['ID'])) + helpRow('Copy a reference entry', rawKeys(['Enter']));
  h += '<div class="help-sect legend">Move</div>' + NAV_KEYS.map(function (r) { return helpRow(r[0], rawKeys(r[1])); }).join('');
  return h;
}
/* The mark is drawn from the "because" and "therefore" signs; the footer names them. */
function helpFootHtml() {
  return '<span class="help-sigil">\u2235</span><span class="legend">because</span><span class="help-sigil">\u2234</span><span class="legend">therefore</span>';
}
function helpOpen() { return overlayShown($('#help-overlay')); }
function openHelp() { closeOverlays(); $('#help-grid').innerHTML = helpHtml(); $('#help-foot').innerHTML = helpFootHtml(); showOverlay($('#help-overlay')); }
function closeHelp() { hideOverlay($('#help-overlay')); }
