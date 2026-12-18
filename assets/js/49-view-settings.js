/* Settings view: MCP service control, theme choices and the screensaver. Nothing here starts a service on its own. */
var MCP_POLL_MS = 5000, MCP_ACTIONS = [['start', 'Start', 'play'], ['stop', 'Stop', 'square'], ['restart', 'Restart', 'refresh-cw']];

function settingsZone(icon, title, id) {
  return '<section class="dir-zone"><div class="dir-zone-label">' + ic(icon, 'ic-sm') + esc(title) + '</div><div class="settings-list" id="' + id + '"></div></section>';
}
function mcpState(m) {
  if (!m) return { tone: 'muted', icon: 'clock', text: 'Checking' };
  if (!m.available) return { tone: 'warn', icon: 'circle-alert', text: 'Server script not found' };
  if (m.running) return { tone: 'ok', icon: 'circle-check', text: 'Running - PID ' + m.pid };
  if (m.port_open) return { tone: 'warn', icon: 'circle-alert', text: 'Port in use by another process' };
  return { tone: 'muted', icon: 'circle-x', text: 'Stopped' };
}
function mcpOff(m, v, name) {
  if (v.settings.busy || !m || !m.available) return true;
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
  host.appendChild(HvSettings.row('Hyperspace tools service', 'Shared with agent sessions on port ' + (m ? m.port : '') + '. It stays up after this app closes, and starts only when you press Start.', mcpControl(v)));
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
    var b = e.target.closest('[data-mcp]');
    if (b && !b.disabled) mcpAct(v, b.getAttribute('data-mcp'));
  });
}
function settingsMount(host, v) {
  v.settings = { mcp: null, busy: '', theme: null };
  host.innerHTML = settingsZone('terminal', 'MCP service', 'set-mcp') + settingsZone('palette', 'Theme', 'set-theme') + settingsZone('monitor', 'Screensaver', 'set-saver');
  setViewStats(dirStat(pad2(3), 'Sections'));
  mcpRender(v);
  settingsBind(host, v);
  mcpRefresh(v);
  themeLoad(v);
  saverRender(v);
  viewPoll(function () { mcpRefresh(v); }, MCP_POLL_MS);
}
VIEWS.settings.mount = settingsMount;
