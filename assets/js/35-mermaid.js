/* Mermaid: vendored library loaded on first use through the bridge, rendered in strict mode. */
var mermaidReady = null;
var mermaidCount = 0;

function loadMermaid() {
  if (mermaidReady) return mermaidReady;
  mermaidReady = bridge('mermaid_source').then(function (src) {
    if (!src) throw new Error('mermaid unavailable');
    return new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = URL.createObjectURL(new Blob([src], { type: 'text/javascript' }));
      s.onload = function () {
        window.mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: document.documentElement.classList.contains('a11y-bw-theme') ? 'default' : 'dark' });
        resolve(window.mermaid);
      };
      s.onerror = function () { reject(new Error('mermaid failed to load')); };
      document.head.appendChild(s);
    });
  });
  mermaidReady.catch(function () { mermaidReady = null; });
  return mermaidReady;
}

function mermaidFailed(pre, message) {
  var note = document.createElement('div');
  note.className = 'mermaid-error';
  note.textContent = message;
  pre.parentNode.insertBefore(note, pre);
}

function renderMermaid(root) {
  var blocks = $$('pre.mermaid', root);
  if (!blocks.length) return;
  loadMermaid().then(function (mm) {
    return blocks.reduce(function (chain, pre) {
      return chain.then(function () {
        if (!pre.isConnected) return null;
        return mm.render('nv-mermaid-' + (++mermaidCount), pre.textContent).then(function (out) {
          pre.innerHTML = out.svg;
          pre.setAttribute('data-rendered', '1');
        }).catch(function () { mermaidFailed(pre, 'Diagram could not be drawn.'); });
      });
    }, Promise.resolve());
  }).catch(function () { blocks.forEach(function (pre) { mermaidFailed(pre, 'Diagram support is unavailable.'); }); });
}
