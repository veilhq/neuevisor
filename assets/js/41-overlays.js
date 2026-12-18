/* Overlay bookkeeping shared by the command bar, help and launcher, plus match highlighting. */
function overlayOpen() { return CB.open || helpOpen() || launcherOpen() || dialogOpen() || roadDetailOpen(); }
function closeOverlays() {
  closeMenu();
  closeRoadDetail();
  if (dialogOpen()) closeDialog(true);
  if (CB.open) closeCb();
  closeHelp();
  setLauncher(false);
}
function terms(q) { return q.toLowerCase().split(/\s+/).filter(Boolean).slice(0, 8); }
function hl(text, ts) {
  var src = ts.slice().sort(function (p, q) { return q.length - p.length; }).map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); });
  if (!src.length) return esc(text);
  var re = new RegExp(src.join('|'), 'ig'), out = '', last = 0, m;
  while ((m = re.exec(text))) {
    if (!m[0].length) { re.lastIndex++; continue; }
    out += esc(text.slice(last, m.index)) + '<span class="hl">' + esc(m[0]) + '</span>';
    last = m.index + m[0].length;
  }
  return out + esc(text.slice(last));
}
