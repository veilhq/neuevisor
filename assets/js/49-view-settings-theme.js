/* Settings view, Theme and Maps tabs: the ecosystem theme every hyper app paints with - a built-in or user gradient map, or a custom accent, and light mode. */
var THEME_MAPS = [['mono', 'Mono'], ['frost2', 'Frost'], ['tundra', 'Tundra'], ['nordic', 'Nordic'], ['chase', 'Chase'], ['custom', 'Custom']];
var THEME_PALETTES = [['split', 'Split'], ['triadic', 'Triadic'], ['analogous', 'Analogous'], ['square', 'Square'], ['complement', 'Complement']];
var THEME_SWATCHES = [['accent', 'Accent'], ['warm', 'Warm'], ['cool', 'Cool'], ['comp', 'Complement']];
var THEME_STATES = [['success', 'Success'], ['warning', 'Warning'], ['error', 'Error'], ['info', 'Info']];
var THEME_RAMP_AT = [0.1, 0.32, 0.55, 0.78, 1];
var THEME_RAMP_BASE = '#030305';

function themeAfter(v, call) {
  return call.then(function (res) {
    if (!res || !res.ok) { notify((res && res.error) || 'The theme was not saved', 'error'); return; }
    v.settings.theme = res;
    applyAccent(res.palette);
    if (viewLive(v)) themeRender(v);
  });
}
function themeSet(v, values) { return themeAfter(v, bridge('theme_set', values)); }

function themeColor(value, label, testId, onPick) {
  var input = document.createElement('input');
  input.type = 'color';
  input.className = 'settings-color';
  input.value = value;
  input.setAttribute('data-testid', testId);
  input.setAttribute('aria-label', label);
  input.setAttribute('data-tooltip', label);
  input.addEventListener('change', function () { onPick(input.value); });
  return input;
}
// A row of color inputs, one per [key, label] pair, read from src.
function themeColors(pairs, src, testPrefix, onPick) {
  var box = document.createElement('div');
  box.className = 'settings-controls';
  pairs.forEach(function (p, i) {
    box.appendChild(themeColor(src[p[0]], p[1], testPrefix + p[0], function (hex) { onPick(p[0], hex, i); }));
  });
  return box;
}
function themeButton(label, icon, testId, onClick) {
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'text-button';
  b.setAttribute('data-testid', testId);
  b.innerHTML = ic(icon, 'text-button-glyph') + esc(label);
  b.addEventListener('click', onClick);
  return b;
}
function themeControls(nodes) {
  var box = document.createElement('div');
  box.className = 'settings-controls';
  nodes.forEach(function (n) { box.appendChild(n); });
  return box;
}

function themeStrip(cls, colors) {
  var strip = document.createElement('span');
  strip.className = cls;
  colors.forEach(function (c) { var s = document.createElement('span'); s.style.background = c; strip.appendChild(s); });
  return strip;
}
// The user's maps as a grid of tiles: the four swatches as the fill, the ramp under them, then name and accent hex.
function themeMapList(v, maps, current) {
  var box = document.createElement('div');
  box.className = 'theme-maps';
  maps.forEach(function (m) {
    var b = document.createElement('button'), meta = document.createElement('span');
    b.type = 'button';
    b.className = 'theme-map';
    b.setAttribute('aria-pressed', m.key === current ? 'true' : 'false');
    b.setAttribute('data-testid', 'theme-user-' + m.key);
    b.appendChild(themeStrip('theme-map-swatches', THEME_SWATCHES.map(function (p) { return m[p[0]]; })));
    if (m.ramp) b.appendChild(themeStrip('theme-map-ramp', m.ramp));
    meta.className = 'theme-map-meta';
    meta.innerHTML = '<span class="theme-map-name">' + esc(m.name) + '</span><span class="theme-map-hex">' + esc(m.accent) + '</span>';
    b.appendChild(meta);
    if (m.key === current) b.insertAdjacentHTML('beforeend', '<span class="theme-map-mark">' + ic('check') + '</span>');
    b.addEventListener('click', function () { if (m.key !== current) themeSet(v, { mode: 'preset', gradientMap: m.key }); });
    box.appendChild(b);
  });
  return box;
}
function themeActiveMap(t) {
  if (t.mode !== 'preset') return null;
  return (t.userMaps || []).filter(function (m) { return m.key === t.gradientMap; })[0] || null;
}
function themeMixHex(a, b, at) {
  var out = '#';
  for (var i = 1; i < 7; i += 2) {
    var x = parseInt(a.slice(i, i + 2), 16), y = parseInt(b.slice(i, i + 2), 16);
    out += ('0' + Math.round(x + (y - x) * at).toString(16)).slice(-2);
  }
  return out;
}
function themeSaveMap(v, m, patch) {
  var entry = { name: m.name, accent: m.accent, warm: m.warm, cool: m.cool, comp: m.comp, semantics: m.semantics, ramp: m.ramp };
  Object.keys(patch).forEach(function (k) { entry[k] = patch[k]; });
  return themeAfter(v, bridge('theme_save_map', m.key, entry));
}
function themeNameDialog(title, value, label, run) {
  openDialog({ title: title, input: { label: 'Map name', placeholder: 'Map name', value: value },
    validate: function (s) { return s.trim() ? '' : 'Give the map a name'; },
    buttons: [{ label: 'Cancel', cancel: true }, { label: label, primary: true, run: function (s) { run(s.trim()); } }] });
}
function themeNewMap(v) {
  themeNameDialog('Save as a map', '', 'Save', function (name) { themeAfter(v, bridge('theme_new_map', name)); });
}
function themeDeleteMap(v, m) {
  openDialog({ title: 'Delete ' + m.name + '?', hint: 'Apps on this map move to Mono.',
    buttons: [{ label: 'Cancel', cancel: true }, { label: 'Delete', danger: true, run: function () { themeAfter(v, bridge('theme_delete_map', m.key)); } }] });
}

// Editor rows for the user map in force: name, swatches, state colors and the optional ramp.
function themeMapRows(v, m, t) {
  var H = HvSettings, rows = [], sem = m.semantics || t.defaultSemantics;
  rows.push(H.row(m.name, 'Your map. Edits reach every hyper app.', themeControls([
    themeButton('Rename', 'pencil', 'theme-map-rename', function () { themeNameDialog('Rename map', m.name, 'Rename', function (name) { themeSaveMap(v, m, { name: name }); }); }),
    themeButton('Delete', 'trash', 'theme-map-delete', function () { themeDeleteMap(v, m); })])));
  rows.push(H.row('Swatches', 'Accent, warm, cool and complement.', themeColors(THEME_SWATCHES, m, 'theme-swatch-', function (k, hex) {
    var patch = {}; patch[k] = hex; themeSaveMap(v, m, patch);
  })));
  rows.push(H.row('State colors', 'Success, warning, error and info.', themeColors(THEME_STATES, sem, 'theme-state-', function (k, hex) {
    var next = {}; THEME_STATES.forEach(function (p) { next[p[0]] = sem[p[0]]; }); next[k] = hex; themeSaveMap(v, m, { semantics: next });
  })));
  rows.push(H.row('Ramp', 'Five stops for magnitude, dark to bright. Off, it follows the accent.', H.switchControl(!!m.ramp, function (on) {
    themeSaveMap(v, m, { ramp: on ? THEME_RAMP_AT.map(function (at) { return themeMixHex(THEME_RAMP_BASE, m.accent, at); }) : null });
  }, 'theme-ramp')));
  if (m.ramp) {
    var stops = THEME_RAMP_AT.map(function (_, i) { return [String(i), 'Stop ' + (i + 1)]; });
    rows.push(H.row('Ramp stops', '', themeColors(stops, m.ramp, 'theme-ramp-', function (k, hex, i) {
      var next = m.ramp.slice(); next[i] = hex; themeSaveMap(v, m, { ramp: next });
    })));
  }
  return rows;
}
// Theme tab: the built-in maps or a custom accent, and light mode.
function themeRows(v, t) {
  var H = HvSettings, custom = t.mode === 'custom', mine = themeActiveMap(t), rows = [];
  var desc = mine ? 'Your map ' + mine.name + ' is in force; pick it under Maps.' : 'A gradient map, or one custom accent. Every hyper app follows it.';
  rows.push(H.row('Color scheme', desc, H.segmented(THEME_MAPS, custom ? 'custom' : t.gradientMap,
    function (k) { themeSet(v, k === 'custom' ? { mode: 'custom' } : { mode: 'preset', gradientMap: k }); }, 'theme-map-')));
  if (custom) {
    rows.push(H.row('Accent', 'The base color the palette is built from.', themeColor(t.accent, 'Accent color', 'theme-accent', function (hex) {
      themeSet(v, { mode: 'custom', accent: hex });
    })));
    rows.push(H.row('Palette', 'How the supporting colors follow the accent.', H.segmented(THEME_PALETTES, t.paletteMode,
      function (k) { themeSet(v, { paletteMode: k }); }, 'theme-palette-')));
  }
  rows.push(H.row('Light mode', 'Dark text on a light page.', H.switchControl(t.lightMode, function (on) { themeSet(v, { lightMode: on }); }, 'theme-light')));
  return rows;
}
// Maps tab: save the colors in force, then the saved maps as tiles.
function themeMapsRows(v, t) {
  var mine = themeActiveMap(t), maps = t.userMaps || [], rows = [];
  rows.push(HvSettings.row('Save as a map', 'Keep the colors in force as a map you can edit.', themeButton('Save as map', 'plus', 'theme-map-new', function () { themeNewMap(v); })));
  var box = document.createElement('div');
  box.className = 'theme-maps-box';
  if (maps.length) box.appendChild(themeMapList(v, maps, mine ? mine.key : ''));
  else box.innerHTML = viewNote('layers', 'No saved maps yet.');
  rows.push(box);
  return rows;
}
function themeFill(id, rows) {
  var host = $('#' + id);
  if (!host) return;
  host.innerHTML = '';
  rows.forEach(function (r) { host.appendChild(r); });
}
function themeRender(v) {
  var t = v.settings.theme, mine = t && themeActiveMap(t), edit = $('#set-map-edit');
  if (!t) return;
  themeFill('set-theme', themeRows(v, t));
  themeFill('set-maps', themeMapsRows(v, t));
  themeFill('set-map-edit', mine ? themeMapRows(v, mine, t) : []);
  if (edit && !mine) edit.innerHTML = viewNote('pencil', 'Pick one of your maps to edit it. Built-in maps stay fixed; save one as a map to change its colors.');
}
function themeLoad(v) {
  bridge('theme_state').then(function (res) {
    if (!viewLive(v) || !res) return;
    v.settings.theme = res;
    themeRender(v);
  });
}
