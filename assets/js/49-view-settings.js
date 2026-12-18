/* Settings view: tabs for the theme, the user's maps, the screensaver and the MCP service. Nothing here starts a service on its own. */
var MCP_POLL_MS = 5000, MCP_ACTIONS = [['start', 'Start', 'play'], ['stop', 'Stop', 'square'], ['restart', 'Restart', 'refresh-cw']];
// Each tab: [id, label, its zones as [icon, title, list id]].
var SETTINGS_TABS = [
  ['theme', 'Theme', [['palette', 'Color scheme', 'set-theme']]],
  ['maps', 'Maps', [['layers', 'Your maps', 'set-maps'], ['pencil', 'Map in force', 'set-map-edit']]],
  ['saver', 'Screensaver', [['monitor', 'Screensaver', 'set-saver']]],
  ['service', 'Service', [['terminal', 'MCP service', 'set-mcp']]]
];
var settingsTab = 'theme';

function settingsZone(icon, title, id) {
  return '<section class="dir-zone" id="' + id + '-zone"><div class="dir-zone-label">' + ic(icon, 'ic-sm') + esc(title) + '</div><div class="settings-list" id="' + id + '"></div></section>';
}
function settingsTabsHtml() {
  var rail = SETTINGS_TABS.map(function (t) {
    return '<button class="nav-tab nav-tab-folder settings-tab" type="button" id="settings-tabbtn-' + t[0] + '" data-tab="' + t[0] + '" data-testid="settings-tab-' + t[0] + '" aria-controls="settings-tab-' + t[0] + '">' + esc(t[1]) + '</button>';
  }).join('');
  var panels = SETTINGS_TABS.map(function (t) {
    return '<div class="settings-tab-panel" id="settings-tab-' + t[0] + '" role="tabpanel" aria-labelledby="settings-tabbtn-' + t[0] + '">' +
      t[2].map(function (z) { return settingsZone(z[0], z[1], z[2]); }).join('') + '</div>';
  }).join('');
  return '<nav class="settings-tabs tab-rail" id="settings-tabs" aria-label="Settings sections">' + rail + '</nav>' + panels;
}
function settingsSelect(name) {
  settingsTab = name;
  $$('#settings-tabs .settings-tab').forEach(function (b) {
    var on = b.getAttribute('data-tab') === name;
    b.classList.toggle('nav-tab-active', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;
  });
  $$('.view-settings .settings-tab-panel').forEach(function (p) { p.hidden = p.id !== 'settings-tab-' + name; });
  // Previews size to their frame, so they draw once their tab shows.
  if (name === 'saver') saverDrawAll();
}
function mcpState(m) {
  if (!m) return { tone: 'muted', icon: 'clock', text: 'Checking' };
  if (m.running) return { tone: 'ok', icon: 'circle-check', text: 'Running - PID ' + m.pid };
  if (m.port_open) return { tone: 'warn', icon: 'circle-alert', text: 'Port in use by another process' };
  return { tone: 'muted', icon: 'circle-x', text: 'Stopped' };
}
function mcpOff(m, v, name) {
  if (v.settings.busy || !m) return true;
  return name === 'start' ? m.running : name === 'stop' ? !m.running : false;
}
function mcpControl(v) {
  var m = v.settings.mcp, s = mcpState(m), box = document.createElement('div');
  box.className = 'settings-controls';
  box.innerHTML = '<span class="mcp-state mcp-' + s.tone + '" data-testid="mcp-state">' + ic(s.icon, 'ic-sm') + '<span>' + esc(s.text) + '</span></span>' +
    MCP_ACTIONS.map(function (a) {
      return '<button class="text-button" data-mcp="' + a[0] + '"' + (mcpOff(m, v, a[0]) ? ' disabled' : '') + '>' + ic(a[2], 'text-button-glyph') + esc(a[1]) + '</button>';
    }).join('');
  return box;
}
function mcpRender(v) {
  var host = $('#set-mcp'), m = v.settings.mcp;
  if (!host) return;
  host.innerHTML = '';
  host.appendChild(HvSettings.row('Visor service', 'Search and the visor MCP for agent sessions, on port ' + (m ? m.port : '') + '. It stays up after this app closes.', mcpControl(v)));
}
function mcpRefresh(v) {
  return bridge('mcp_status').then(function (res) {
    if (!viewLive(v) || !res) return;
    v.settings.mcp = res;
    mcpRender(v);
  });
}
function mcpAct(v, name) {
  if (v.settings.busy) return;
  v.settings.busy = name;
  mcpRender(v);
  bridge('mcp_' + name).then(function (res) {
    v.settings.busy = '';
    if (!res || !res.ok) notify((res && res.error) || 'The service did not respond', 'error');
    else if (res.warning) notify('Service started, but it is ' + res.warning, 'warning');
    if (viewLive(v)) mcpRefresh(v);
  });
}
function settingsBind(host, v) {
  host.addEventListener('click', function (e) {
    var b = e.target.closest('[data-mcp]'), tab = e.target.closest('#settings-tabs [data-tab]');
    if (b && !b.disabled) mcpAct(v, b.getAttribute('data-mcp'));
    if (tab) settingsSelect(tab.getAttribute('data-tab'));
  });
  HvTabs.register({ tablist: $('#settings-tabs'), tabSelector: '.settings-tab', onSelect: function (b) { settingsSelect(b.getAttribute('data-tab')); } });
}
function settingsMount(host, v) {
  v.settings = { mcp: null, busy: '', theme: null };
  host.innerHTML = settingsTabsHtml();
  setViewStats(dirStat(pad2(SETTINGS_TABS.length), 'Tabs'));
  settingsSelect(settingsTab);
  mcpRender(v);
  settingsBind(host, v);
  mcpRefresh(v);
  themeLoad(v);
  saverRender(v);
  viewPoll(function () { mcpRefresh(v); }, MCP_POLL_MS);
}
VIEWS.settings.mount = settingsMount;
