/* Settings view, Screensaver section: mode cards with previews, the selected mode's stage and settings, then idle, clock and palette. */
var SS_IDLE = [[0, 'Off'], [60000, '1 min'], [120000, '2 min'], [300000, '5 min'], [600000, '10 min'], [900000, '15 min'], [1800000, '30 min']];
var SS_HUES = [['red', 'Red'], ['morph', 'Morph'], ['blue', 'Blue']];
var SS_BASES = [['color', 'Color'], ['black', 'Black'], ['grey', 'Grey']];
var SS_PATTERNS = [['trig', 'Trig Waves'], ['interference', 'Interference'], ['plasma', 'Plasma'], ['swirl', 'Swirl'],
  ['lissajous', 'Lissajous'], ['tunnel', 'Tunnel'], ['kaleidoscope', 'Kaleidoscope'], ['inkfold', 'Ink Fold'], ['inkfold3', 'Ink Fold III'],
  ['seamfold', 'Seam Fold'], ['iris', 'Iris'], ['fracture', 'Fracture'], ['phasefold', 'Phase Fold'], ['logzoom', 'Log Zoom'],
  ['inkseam', 'Ink Seam'], ['superform', 'Superform'], ['chladni', 'Chladni'], ['chladniknots', 'Chladni Knots'], ['spiderweb', 'Spiderweb'],
  ['moirerose', 'Moire Rose'], ['wavecolumns', 'Wave Columns'], ['wavecolumnspacked', 'Wave Columns Packed'], ['worley', 'Worley Cells'],
  ['worleyseams', 'Worley Seams'], ['worleytiles', 'Worley Tiles'], ['lavalamp', 'Lava Lamp'], ['ridged', 'Ridged'],
  ['ridgedpulse', 'Ridged Pulse'], ['billow', 'Billow'], ['flow', 'Flow Noise']];

function saverModes() {
  return SS_ORDER.filter(function (id) { return window.ssModes && window.ssModes[id]; });
}
function saverMeta(id) { return (window.ssModes[id] && window.ssModes[id].meta) || {}; }

// A static preview drawn at the frame's real pixel size, so it keeps the frame's aspect.
function saverDraw(canvas, id) {
  var rect = canvas.parentNode.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  var w = Math.max(1, Math.round(rect.width * dpr)), h = Math.max(1, Math.round(rect.height * dpr)), ctx = canvas.getContext('2d');
  canvas.width = w;
  canvas.height = h;
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, w, h);
  try { window.__screensaver.preview(id, ctx, w, h); } catch (e) { /* a mode without a preview keeps the black frame */ }
}
function saverDrawAll() {
  requestAnimationFrame(function () {
    $$('#set-saver canvas[data-ss-preview]').forEach(function (c) {
      saverDraw(c, c.getAttribute('data-ss-preview') || window.__screensaver.getMode());
    });
  });
}
function saverFrame(id, cls) {
  return '<span class="ss-frame ' + cls + '"><canvas class="ss-preview" data-ss-preview="' + (id || '') + '"></canvas></span>';
}

function saverCards() {
  var current = window.__screensaver.getMode(), box = document.createElement('div');
  box.className = 'ss-modes';
  box.innerHTML = saverModes().map(function (id) {
    var meta = saverMeta(id);
    return '<button class="ss-mode" data-ss-mode="' + id + '" data-testid="ss-mode-' + id + '" aria-pressed="' + (id === current) + '" title="' + esc(meta.desc || '') + '">' +
      saverFrame(id, 'ss-frame-card') + '<span class="ss-mode-name">' + esc(meta.name || id) + '</span></button>';
  }).join('');
  box.addEventListener('click', function (e) {
    var b = e.target.closest('[data-ss-mode]');
    if (!b || b.getAttribute('aria-pressed') === 'true') return;
    window.__screensaver.setMode(b.getAttribute('data-ss-mode'));
    $$('[data-ss-mode]', box).forEach(function (m) { m.setAttribute('aria-pressed', String(m === b)); });
    saverStage();
    saverOptions();
    saverDrawAll();
  });
  return box;
}

function saverStartControl() {
  var b = document.createElement('button');
  b.className = 'text-button';
  b.setAttribute('data-testid', 'ss-start');
  b.innerHTML = ic('play', 'text-button-glyph') + 'Start now';
  b.addEventListener('click', ssStartNow);
  return b;
}
function saverStage() {
  var host = $('#ss-stage'), id = window.__screensaver.getMode(), meta = saverMeta(id);
  if (!host) return;
  host.innerHTML = saverFrame('', 'ss-frame-stage') + '<div class="ss-stage-foot"><div class="ss-stage-text">' +
    '<span class="ss-stage-name" data-testid="ss-stage-name">' + esc(meta.name || id) + '</span>' +
    '<span class="ss-stage-desc">' + esc(meta.desc || '') + ' Any key or click returns to the reader.</span></div></div>';
  $('.ss-stage-foot', host).appendChild(saverStartControl());
}

// One option per pattern the GL Dither build knows; both dither modes read the same choice.
function saverPatternControl() {
  var api = window.__screensaver, has = window.ssDitherFields ? window.ssDitherFields.has : function () { return true; };
  var sel = document.createElement('select');
  sel.className = 'form-select ss-select';
  sel.setAttribute('data-testid', 'ss-pattern');
  sel.setAttribute('aria-label', 'Pattern');
  sel.innerHTML = SS_PATTERNS.filter(function (p) { return has(p[0]); }).map(function (p) {
    return '<option value="' + p[0] + '">' + esc(p[1]) + '</option>';
  }).join('');
  sel.value = api.getDitherPattern();
  sel.addEventListener('change', function () { api.setDitherPattern(sel.value); saverDrawAll(); });
  return sel;
}
function saverModeRows(id) {
  var H = HvSettings, api = window.__screensaver, redraw = function () { saverOptions(); saverDrawAll(); };
  if (id === 'grid' && window.__gridMouse) {
    return [H.row('Mouse interaction', 'The grid tilts and speeds up with the pointer.',
      H.switchControl(window.__gridMouse.get(), function (on) { window.__gridMouse.set(on); saverOptions(); }, 'ss-grid-mouse'))];
  }
  if (id === 'gl-dither' || id === 'glyph-dither') {
    return [H.row('Pattern', 'The field the dither is drawn from.', saverPatternControl())];
  }
  if (id === 'glyph-chase') {
    return [
      H.row('Color', 'One hue, or a slow morph between red and blue.', H.segmented(SS_HUES, api.getChaseHue(), function (k) { api.setChaseHue(k); redraw(); }, 'ss-hue-')),
      H.row('Base', 'The field under the glyphs.', H.segmented(SS_BASES, api.getChaseBase(), function (k) { api.setChaseBase(k); redraw(); }, 'ss-base-')),
      H.row('Mirror', 'The right half reflects the left.', H.switchControl(api.getChaseMirror(), function (on) { api.setChaseMirror(on); redraw(); }, 'ss-mirror'))
    ];
  }
  return [];
}
function saverOptions() {
  var host = $('#ss-options');
  if (!host) return;
  host.innerHTML = '';
  saverModeRows(window.__screensaver.getMode()).forEach(function (r) { host.appendChild(r); });
}

function saverClockControl() {
  var api = window.__screensaver, faces = window.ssClockFaces || {}, sel = document.createElement('select');
  sel.className = 'form-select ss-select';
  sel.setAttribute('data-testid', 'ss-clock');
  sel.setAttribute('aria-label', 'Clock face');
  sel.innerHTML = '<option value="none">None</option>' + Object.keys(faces).map(function (k) {
    return '<option value="' + k + '">' + esc((faces[k].meta || {}).name || k) + '</option>';
  }).join('');
  sel.value = api.getClockFace();
  sel.addEventListener('change', function () { api.setClockFace(sel.value); });
  return sel;
}
function saverGeneral() {
  var host = $('#ss-general'), H = HvSettings, api = window.__screensaver;
  if (!host) return;
  host.innerHTML = '';
  host.appendChild(H.row('Idle time', 'How long to wait without input before it starts.', H.segmented(SS_IDLE, api.getIdleTimeout(),
    function (ms) { api.setIdleTimeout(ms); saverGeneral(); }, 'ss-idle-')));
  host.appendChild(H.row('Clock face', 'The clock shown over the screensaver.', saverClockControl()));
  host.appendChild(H.row('Use full palette', 'Draw with the whole theme palette instead of the accent alone.',
    H.switchControl(api.getUsePalette(), function (on) { api.setUsePalette(on); saverGeneral(); saverDrawAll(); }, 'ss-palette')));
}

function saverRender() {
  var host = $('#set-saver');
  if (!host) return;
  host.innerHTML = '';
  if (!window.__screensaver) { host.innerHTML = viewNote('circle-alert', 'The screensaver did not load.'); return; }
  var stack = HvSettings.row('Mode', 'Shown after the idle time, or when you press s.', null);
  stack.classList.add('settings-row-stack');
  stack.appendChild(saverCards());
  var stage = document.createElement('div');
  stage.className = 'ss-stage';
  stage.id = 'ss-stage';
  stack.appendChild(stage);
  host.appendChild(stack);
  host.insertAdjacentHTML('beforeend', '<div class="ss-group" id="ss-options"></div><div class="ss-group" id="ss-general"></div>');
  saverStage();
  saverOptions();
  saverGeneral();
  saverDrawAll();
}
