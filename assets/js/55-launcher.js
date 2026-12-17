/* Launcher layer: the hyper app tiles, shown over the empty reader and on the a key. */
function loadApps() { return bridge('list_apps').then(function (list) { S.apps = list || []; }); }
function launcherRowHtml() {
  return '<div class="launcher-row">' + S.apps.map(function (a, i) {
    var svg = '<svg class="launcher-icon" viewBox="' + esc(a.viewBox) + '" fill="currentColor" aria-hidden="true">' + a.inner + '</svg>';
    return a.active ? '<div class="launcher-box active" style="--launcher-i: ' + i + '" data-tooltip="' + esc(a.label) + '" aria-label="' + esc(a.label) + ' (active)">' + svg + '</div>'
      : '<button class="launcher-box" style="--launcher-i: ' + i + '" data-launch="' + esc(a.id) + '" data-tooltip="' + esc(a.label) + '" aria-label="Launch ' + esc(a.label) + '">' + svg + '</button>';
  }).join('') + '</div>';
}
function launcherOpen() { return $('#app-launcher').classList.contains('open'); }
function setLauncher(open) {
  var el = $('#app-launcher');
  if (open === launcherOpen()) return;
  if (open) el.innerHTML = launcherRowHtml() + '<span class="app-launcher-subtitle legend">Choose an app to launch</span>';
  el.style.setProperty('--launcher-n', S.apps.length);
  /* Commit the fresh tiles' hidden state first so the staggered transition runs. */
  if (open) void el.offsetWidth;
  el.classList.toggle('open', open);
}
function openLauncher() {
  closeOverlays();
  (S.apps.length ? Promise.resolve() : loadApps()).then(function () { setLauncher(true); });
}
function launchApp(id) {
  setLauncher(false);
  var app = S.apps.filter(function (a) { return a.id === id; })[0];
  bridge('launch_app', id).then(function (res) {
    var name = app ? app.label : id;
    if (res && res.ok) notify(name + (res.focused ? ' brought to the front' : ' is starting'), 'success');
    else notify('Could not launch ' + name, 'error');
  });
}
