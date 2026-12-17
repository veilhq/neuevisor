/* Boot splash: lift once start-up marks the page ready and the icon has finished fading in. */
var splashEl = document.getElementById('app-splash'), HELD_DIAGRAM_WAIT_MS = 1500;

function splashFadeMs() {
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return 0;
  var v = getComputedStyle(document.documentElement).getPropertyValue('--motion-reveal').trim();
  return v.slice(-2) === 'ms' ? parseFloat(v) : parseFloat(v) * 1000;
}

function liftSplash() {
  if (!splashEl) return;
  splashEl.classList.add('is-leaving');
  document.documentElement.setAttribute('data-splash-done', '1');
  setTimeout(function () { splashEl.classList.add('is-gone'); }, splashFadeMs());
}

/* Bring the splash back over the page, then run done once it is fully shown. */
function coverWithSplash(done) {
  if (!splashEl) { done(); return; }
  splashEl.classList.remove('is-gone');
  void splashEl.offsetWidth;
  splashEl.classList.remove('is-leaving');
  setTimeout(done, splashFadeMs());
}

(function () {
  if (!splashEl) return;
  var root = document.documentElement;
  var shownAt = performance.now(), held = splashEl.classList.contains('is-held');
  function lift() {
    if (held) { liftHeld(performance.now()); return; }
    setTimeout(liftSplash, Math.max(0, splashFadeMs() - (performance.now() - shownAt)));
  }
  /* A refreshed page lands settled: no entrance under the splash, diagrams drawn before it lifts. */
  function liftHeld(start) {
    if ($$('pre.mermaid:not([data-rendered])').length && performance.now() - start < HELD_DIAGRAM_WAIT_MS) {
      setTimeout(function () { liftHeld(start); }, 50);
      return;
    }
    var r = $('#reader');
    clearTimeout(MOTION.timer);
    r.querySelectorAll('.reader-ghost').forEach(function (g) { g.parentNode.removeChild(g); });
    r.classList.add('is-settled');
    liftSplash();
  }

  if (root.getAttribute('data-ready')) { lift(); return; }
  var watch = new MutationObserver(function () {
    if (!root.getAttribute('data-ready')) return;
    watch.disconnect();
    lift();
  });
  watch.observe(root, { attributes: true, attributeFilter: ['data-ready'] });
})();
