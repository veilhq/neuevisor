/* Range view: sign in with a pasted portal token, then a dashboard that refreshes while the view is open. */
var RANGE_STATE_ORDER = ['queued to boot', 'booting', 'running', 'available', 'queued to terminate', 'terminating'];
var RANGE_STATE_COLOR = { 'queued to boot': 'var(--warning)', booting: 'var(--warning)', running: 'var(--live)', available: 'var(--info)',
  'queued to terminate': 'var(--error)', terminating: 'var(--error)' };
var RANGE_MESSAGES = {
  no_token: 'Paste your portal access_token to connect.',
  auth_expired: 'Session expired - re-paste your access_token.',
  network_error: 'Could not reach the portal. Check the environment and your connection.',
  server_error: 'The portal returned an unexpected response.',
  not_configured: 'Range monitoring is not configured in this environment.'
};

function rangeKpi(id, label, value, sub, warn) {
  return '<div class="kpi-tile kpi-tile-display' + (warn ? ' kpi-tile-warn' : '') + '" id="kpi-' + id + '"><div class="kpi-tile-label">' + esc(label) +
    '</div><div class="kpi-tile-value">' + value + '</div><div class="kpi-tile-sub">' + esc(sub) + '</div></div>';
}
function rangeSignInHtml(envs, notice, env) {
  var opts = envs.map(function (k) { return '<option value="' + esc(k) + '"' + (k === env ? ' selected' : '') + '>' + esc(k) + '</option>'; }).join('');
  return '<section class="dir-zone"><div class="dir-zone-label">' + ic('network', 'ic-sm') + 'Sign in</div><form class="range-auth" id="range-auth" autocomplete="off">' +
    '<label class="range-field"><span class="legend">Environment</span><select class="form-select" id="range-env">' + opts + '</select></label>' +
    '<label class="range-field"><span class="legend">Access token</span><input class="form-input" id="range-token" type="password" spellcheck="false" autocomplete="off" placeholder="Paste access_token"></label>' +
    '<div class="range-auth-row"><button class="action-button" type="submit" id="range-connect">Connect</button><span class="range-notice" id="range-notice">' + esc(notice || '') + '</span></div></form></section>';
}
function rangeBoardHtml() {
  return '<div class="range-bar"><span class="range-notice" id="range-notice"></span><span class="legend" id="range-updated"></span>' +
    '<button class="action-button" id="range-disconnect" type="button">Disconnect</button></div><div class="kpi-grid" id="range-kpis"></div>' +
    '<div class="range-cards"><div class="dashboard-card"><div class="dashboard-card-title">' + ic('box', 'ic-sm') + 'AMIs</div><div id="range-ami"></div></div>' +
    '<div class="dashboard-card"><div class="dashboard-card-title">' + ic('activity', 'ic-sm') + 'Instance status</div><div id="range-status"></div></div>' +
    '<div class="dashboard-card"><div class="dashboard-card-title">' + ic('users', 'ic-sm') + 'Sessions by role</div><div id="range-roles"></div></div></div>';
}
function rangeCount(n) { return pad2(typeof n === 'number' ? n : 0); }
function rangeKpisHtml(res) {
  var m = res.monitoring || {}, inst = m.instances || {}, sgs = m.security_groups || { in_ec2: 0, in_dynamo: 0 };
  var orphans = ((m.orphans || {}).instances || []).length, mismatch = sgs.in_ec2 > 0 && sgs.in_ec2 !== sgs.in_dynamo;
  var sess = res.sessions ? rangeCount(res.sessions.total) : '--', cls = res.classrooms ? rangeCount(res.classrooms.total) : '--';
  return rangeKpi('instances', 'Total instances', rangeCount(inst.total_db_instances), orphans ? pad2(orphans) + ' orphaned' : 'in database', orphans > 0) +
    rangeKpi('participants', 'Participants', rangeCount((m.participants || {}).using_instances), 'using instances') +
    rangeKpi('classrooms', 'Classrooms', rangeCount((m.classrooms || {}).using_instances), 'using instances') +
    rangeKpi('sgs', 'Security groups', rangeCount(sgs.in_ec2) + ' / ' + rangeCount(sgs.in_dynamo), 'EC2 / DynamoDB', mismatch) +
    rangeKpi('sessions', 'Active sessions', sess, 'signed in now') + rangeKpi('active', 'Active classrooms', cls, 'with signed-in users');
}
function rangeCharts(res) {
  var inst = (res.monitoring || {}).instances || {}, counts = inst.state_counts || {}, ami = inst.label_counts || inst.ami_distribution || {};
  var roles = (res.sessions || {}).by_role || {};
  HvViz.donut($('#range-ami'), { segments: Object.keys(ami).map(function (k) { return { label: k, value: ami[k] }; }), totalLabel: 'instances', emptyMessage: 'No AMI data' });
  HvViz.bars($('#range-status'), { rows: RANGE_STATE_ORDER.filter(function (s) { return (counts[s] || 0) > 0; })
    .map(function (s) { return { label: s, value: counts[s], color: RANGE_STATE_COLOR[s] }; }) });
  HvViz.donut($('#range-roles'), { segments: Object.keys(roles).map(function (k) { return { label: k, value: roles[k] }; }), totalLabel: 'sessions', emptyMessage: 'No active sessions' });
}
function rangeShowBoard(host, v, res) {
  if (!$('#range-kpis')) host.innerHTML = rangeBoardHtml();
  $('#range-kpis').innerHTML = rangeKpisHtml(res);
  rangeCharts(res);
  $('#range-updated').textContent = 'Updated ' + new Date().toLocaleTimeString();
  $('#range-notice').textContent = '';
  var inst = ((res.monitoring || {}).instances || {}).total_db_instances;
  setViewStats(dirStat(esc(res.env || ''), 'Env') + dirStat(rangeCount(inst), 'Instances'));
}
function rangeSignIn(host, v, notice) {
  clearInterval(v.timer);
  setViewStats('');
  host.innerHTML = rangeSignInHtml(v.envs, notice, v.env);
}
function rangeFail(host, v, res) {
  var text = !res ? 'The reader is not connected.' : RANGE_MESSAGES[res.reason] || res.message || RANGE_MESSAGES.server_error;
  if (res && (res.reason === 'auth_expired' || res.reason === 'no_token')) { rangeSignIn(host, v, text); return; }
  var note = $('#range-notice');
  if (note) note.textContent = text; else rangeSignIn(host, v, text);
}
function rangePoll(host, v) {
  return bridge('range_refresh').then(function (res) {
    if (!viewLive(v)) return;
    if (res && res.ok) rangeShowBoard(host, v, res); else rangeFail(host, v, res);
  });
}
function rangeStart(host, v) {
  v.connected = true;
  host.innerHTML = rangeBoardHtml();
  rangePoll(host, v);
  viewPoll(function () { rangePoll(host, v); }, RANGE_POLL_MS);
}
function rangeBind(host, v) {
  host.addEventListener('submit', function (e) {
    e.preventDefault();
    var input = $('#range-token'), token = input.value, env = $('#range-env').value;
    input.value = '';
    v.env = env;
    bridge('range_connect', token, env).then(function (res) {
      if (!viewLive(v)) return;
      if (res && res.ok) rangeStart(host, v); else rangeSignIn(host, v, (res && res.error) || 'Could not start the session.');
    });
  });
  host.addEventListener('click', function (e) {
    if (!e.target.closest('#range-disconnect')) return;
    bridge('range_disconnect').then(function () { if (viewLive(v)) rangeSignIn(host, v, ''); });
  });
}
function rangeMount(host, v) {
  host.innerHTML = viewNote('clock', 'Checking the range session...');
  bridge('range_status').then(function (st) {
    if (!viewLive(v)) return;
    if (!st || !st.ok) { host.innerHTML = viewNote('circle-alert', 'The range view is not available.'); return; }
    v.envs = st.environments || []; v.env = st.env || v.envs[0];
    rangeBind(host, v);
    if (st.connected) rangeStart(host, v); else rangeSignIn(host, v, RANGE_MESSAGES.no_token);
  });
}
VIEWS.range.mount = rangeMount;
