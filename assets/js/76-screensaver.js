/* Screensaver glue: keeps every screensaver choice across restarts through the bridge, and starts it on request. */
var SS_ORDER = ['glyph-chase', 'grid', 'glyph-dither', 'rorschach', 'gl-particles', 'gl-dither'];
var SS_KEY = 'hypervisor-screensaver-', ssRestoring = false;
var SS_FIELDS = { mode: 'mode', idle: 'idle', 'clock-face': 'clockFace', 'dither-pattern': 'ditherPattern', 'chase-hue': 'chaseHue',
  'chase-base': 'chaseBase', palette: 'palette', 'chase-mirror': 'chaseMirror', 'grid-mouse': 'gridMouse' };
var SS_FLAGS = { palette: 1, chaseMirror: 1, gridMouse: 1 };

window.savePreference = function (key, value) {
  var field = key.indexOf(SS_KEY) === 0 && SS_FIELDS[key.slice(SS_KEY.length)], values = {};
  if (!field || ssRestoring) return;
  values[field] = SS_FLAGS[field] ? value === '1' || value === true : value;
  bridge('screensaver_set', values);
};
function ssApply(res) {
  var api = window.__screensaver;
  api.setMode(res.mode);
  api.setIdleTimeout(res.idle);
  api.setClockFace(res.clockFace);
  api.setUsePalette(res.palette);
  api.setDitherPattern(res.ditherPattern);
  api.setChaseHue(res.chaseHue);
  api.setChaseBase(res.chaseBase);
  api.setChaseMirror(res.chaseMirror);
  if (window.__gridMouse) window.__gridMouse.set(res.gridMouse);
}
function ssRestore() {
  return bridge('screensaver_get').then(function (res) {
    if (!res || !window.__screensaver) return;
    ssRestoring = true;
    try { ssApply(res); } finally { ssRestoring = false; }
  });
}
function ssStartNow() {
  if (dialogOpen() || roadDetailOpen()) return;
  if (window.__screensaver) window.__screensaver.activate();
}
