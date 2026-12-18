/* Page and overlay motion: the outgoing view fades out as a ghost while the new one enters.
   Entrances play once per page; a re-render of the same page lands settled and still. */
var MOTION = { key: null, timer: 0 }, SETTLE_MS = 1600, GHOST_MS = 400, CASCADE_MAX = 12;

function reducedMotion() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
function readerKey() {
  if (S.view) return 'view:' + S.view.id;
  if (S.browse) return 'browse';
  if (S.dirPath !== null && S.dirData) return 'dir:' + S.dirPath;
  return S.doc ? 'doc:' + S.path : 'home';
}
/* Detach an element from ids and input, then remove it once its exit animation ends. */
function ghostOut(el, cls) {
  el.removeAttribute('id');
  el.querySelectorAll('[id]').forEach(function (n) { n.removeAttribute('id'); });
  el.setAttribute('aria-hidden', 'true');
  el.inert = true;
  el.classList.add(cls);
  var done = function () { if (el.parentNode) el.parentNode.removeChild(el); };
  el.addEventListener('animationend', done);
  setTimeout(done, GHOST_MS);
}
function swapReader(html) {
  var r = $('#reader'), key = readerKey(), moved = key !== MOTION.key;
  r.querySelectorAll('.reader-ghost').forEach(function (g) { g.parentNode.removeChild(g); });
  var old = r.firstElementChild;
  if (moved && old && MOTION.key !== null && !reducedMotion()) {
    while (r.lastElementChild !== old) r.removeChild(r.lastElementChild);
    ghostOut(old, 'reader-ghost');
    r.insertAdjacentHTML('afterbegin', html);
  } else {
    r.innerHTML = html;
  }
  MOTION.key = key;
  clearTimeout(MOTION.timer);
  r.classList.toggle('is-settled', !moved);
  if (moved) MOTION.timer = setTimeout(function () { r.classList.add('is-settled'); }, SETTLE_MS);
}
/* Fade an overlay out in place, then hide it; showOverlay cancels a close still in flight. */
function hideOverlay(el) {
  if (!el || el.hidden || el.classList.contains('is-closing')) return;
  clearTimeout(el.closeTimer);
  if (reducedMotion()) { el.hidden = true; return; }
  el.classList.add('is-closing');
  el.inert = true;
  el.closeTimer = setTimeout(function () { el.classList.remove('is-closing'); el.inert = false; el.hidden = true; }, GHOST_MS);
}
function showOverlay(el) {
  clearTimeout(el.closeTimer);
  el.classList.remove('is-closing');
  el.inert = false;
  el.hidden = false;
}
function overlayShown(el) { return !el.hidden && !el.classList.contains('is-closing'); }
/* Number the first rows of a list so they cascade in. */
function cascade(nodes) {
  Array.prototype.slice.call(nodes, 0, CASCADE_MAX).forEach(function (n, i) { n.style.setProperty('--i', i); });
}
