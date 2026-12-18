/* Settings view, Theme section: the ecosystem theme every hyper app paints with - gradient map or custom accent, and light mode. */
var THEME_MAPS = [['mono', 'Mono'], ['frost2', 'Frost'], ['tundra', 'Tundra'], ['nordic', 'Nordic'], ['chase', 'Chase'], ['custom', 'Custom']];
var THEME_PALETTES = [['split', 'Split'], ['triadic', 'Triadic'], ['analogous', 'Analogous'], ['square', 'Square'], ['complement', 'Complement']];

function themeSet(v, values) {
  return bridge('theme_set', values).then(function (res) {
    if (!res || !res.ok) { notify((res && res.error) || 'The theme was not saved', 'error'); return; }
    v.settings.theme = res;
    applyAccent(res.palette);
    if (viewLive(v)) themeRender(v);
  });
}
function themeAccentControl(v, t) {
  var input = document.createElement('input');
  input.type = 'color';
  input.className = 'settings-color';
  input.value = t.accent;
  input.setAttribute('data-testid', 'theme-accent');
  input.setAttribute('aria-label', 'Accent color');
  input.addEventListener('change', function () { themeSet(v, { mode: 'custom', accent: input.value }); });
  return input;
}
function themeRows(v, t) {
  var H = HvSettings, custom = t.mode === 'custom', rows = [];
  rows.push(H.row('Color scheme', 'A gradient map, or one custom accent. Every hyper app follows it.', H.segmented(THEME_MAPS, custom ? 'custom' : t.gradientMap,
    function (k) { themeSet(v, k === 'custom' ? { mode: 'custom' } : { mode: 'preset', gradientMap: k }); }, 'theme-map-')));
  if (custom) {
    rows.push(H.row('Accent', 'The base color the palette is built from.', themeAccentControl(v, t)));
    rows.push(H.row('Palette', 'How the supporting colors follow the accent.', H.segmented(THEME_PALETTES, t.paletteMode,
      function (k) { themeSet(v, { paletteMode: k }); }, 'theme-palette-')));
  }
  rows.push(H.row('Light mode', 'Dark text on a light page.', H.switchControl(t.lightMode, function (on) { themeSet(v, { lightMode: on }); }, 'theme-light')));
  return rows;
}
function themeRender(v) {
  var host = $('#set-theme'), t = v.settings.theme;
  if (!host || !t) return;
  host.innerHTML = '';
  themeRows(v, t).forEach(function (r) { host.appendChild(r); });
}
function themeLoad(v) {
  bridge('theme_state').then(function (res) {
    if (!viewLive(v) || !res) return;
    v.settings.theme = res;
    themeRender(v);
  });
}
