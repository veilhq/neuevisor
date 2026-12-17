/* Small modal prompts: a title, an optional input or list of choices, and a row of buttons. */
var DLG = { spec: null };

function dialogOpen() { var el = $('#dlg-overlay'); return !!el && overlayShown(el); }

function dialogButtonHtml(b, i) {
  var cls = b.primary ? ' action-button-primary' : b.danger ? ' action-button-danger' : '';
  return '<button class="action-button' + cls + '" data-dlg="' + i + '">' + esc(b.label) + '</button>';
}
function dialogInputHtml(inp) {
  var list = (inp.list || []).map(function (o) { return '<option value="' + esc(o) + '"></option>'; }).join('');
  return '<input class="form-input dlg-input" id="dlg-input" type="text" spellcheck="false" autocomplete="off" aria-label="' + esc(inp.label || 'Value') + '" value="' + esc(inp.value || '') + '" placeholder="' + esc(inp.placeholder || '') + '"' + (list ? ' list="dlg-list"' : '') + '>' +
    (list ? '<datalist id="dlg-list">' + list + '</datalist>' : '');
}
function dialogChoicesHtml(choices) {
  return '<div class="dlg-choices">' + choices.map(function (c, i) {
    return '<button class="menu-item' + (c.on ? ' menu-item-on' : '') + '" data-dlg-choice="' + i + '">' + ic(c.icon || 'circle-dashed', 'menu-item-icon') + '<span class="menu-item-label">' + esc(c.label) + '</span></button>';
  }).join('') + '</div>';
}

function openDialog(spec) {
  DLG.spec = spec;
  var body = (spec.input ? dialogInputHtml(spec.input) : '') + (spec.choices ? dialogChoicesHtml(spec.choices) : '');
  $('#dlg-panel').innerHTML = '<div class="modal-head"><h2 class="modal-title">' + esc(spec.title) + '</h2></div>' +
    (spec.hint ? '<p class="modal-hint">' + esc(spec.hint) + '</p>' : '') + (body ? '<div class="modal-body">' + body + '</div>' : '') +
    '<div class="modal-actions">' + (spec.buttons || []).map(dialogButtonHtml).join('') + '</div>';
  showOverlay($('#dlg-overlay'));
  var inp = $('#dlg-input'), primary = $('#dlg-panel .action-button-primary') || $('#dlg-panel .action-button');
  if (inp) { inp.focus(); inp.select(); } else if (primary) primary.focus();
}

function closeDialog(cancelled) {
  var spec = DLG.spec;
  DLG.spec = null;
  hideOverlay($('#dlg-overlay'));
  if (cancelled && spec && spec.onCancel) spec.onCancel();
}

function dialogPress(i) {
  var spec = DLG.spec, b = spec && spec.buttons[i], inp = $('#dlg-input'), val = inp ? inp.value : '';
  if (!b) return;
  if (b.cancel) { closeDialog(true); return; }
  var bad = spec.validate && !b.skipCheck ? spec.validate(val) : '';
  if (bad) { notify(bad, 'warn'); return; }
  closeDialog(false);
  if (b.run) b.run(val);
}

document.addEventListener('click', function (e) {
  var b = e.target.closest('[data-dlg]'), c = e.target.closest('[data-dlg-choice]');
  if (b) dialogPress(+b.getAttribute('data-dlg'));
  else if (c && DLG.spec) { var ch = DLG.spec.choices[+c.getAttribute('data-dlg-choice')]; closeDialog(false); if (ch && ch.run) ch.run(); }
  else if (e.target.id === 'dlg-overlay') closeDialog(true);
});
document.addEventListener('keydown', function (e) {
  if (e.key !== 'Enter' || !dialogOpen() || !e.target.classList.contains('dlg-input')) return;
  e.preventDefault();
  var spec = DLG.spec, i = spec ? spec.buttons.findIndex(function (b) { return b.primary; }) : -1;
  if (i >= 0) dialogPress(i);
});
