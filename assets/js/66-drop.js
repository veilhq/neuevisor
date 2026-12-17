/* Drop import: markdown files dropped on the window ask for a destination folder, then open. */
var IMPORT_DEFAULT = '.external';
var dragDepth = 0;

function hasFiles(e) { return !!e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') >= 0; }
function dropShown(on) {
  var el = $('#drop-overlay');
  if (on) showOverlay(el); else hideOverlay(el);
}

function runImport(files, dest) {
  Promise.all(files.map(function (f) {
    return f.text().then(function (txt) { return bridge('import_doc', f.name, txt, dest); }, function () { return null; });
  })).then(function (results) {
    var done = results.filter(function (r) { return r && r.ok; });
    results.forEach(function (r) { if (!r || r.error) notify(failText(r, 'Import failed'), 'error'); });
    if (!done.length) return;
    notify('Imported ' + done.length + (done.length === 1 ? ' document' : ' documents'), 'success');
    loadCatalog().then(function () { openDoc(done[0].path); });
  });
}

function importFiles(files) {
  var list = Array.prototype.slice.call(files || []);
  var md = list.filter(function (f) { return /\.md$/i.test(f.name); }), skipped = list.length - md.length;
  if (skipped) notify(md.length ? skipped + ' skipped - only .md files can be imported' : 'Only markdown (.md) files can be imported', 'error');
  if (!md.length) return;
  bridge('list_folders').then(function (folders) {
    openDialog({
      title: 'Import ' + (md.length === 1 ? md[0].name : md.length + ' documents'), hint: 'Pick the folder to import into. Existing files are never replaced.',
      input: { value: IMPORT_DEFAULT, placeholder: IMPORT_DEFAULT, label: 'Destination folder', list: folders || [] },
      buttons: [{ label: 'Import', primary: true, run: function (v) { runImport(md, v.trim().replace(/^\/+|\/+$/g, '') || IMPORT_DEFAULT); } }, { label: 'Cancel', cancel: true }]
    });
  });
}

window.addEventListener('dragenter', function (e) { if (hasFiles(e)) { dragDepth++; dropShown(true); } });
window.addEventListener('dragover', function (e) { if (hasFiles(e)) e.preventDefault(); });
window.addEventListener('dragleave', function (e) { if (hasFiles(e) && --dragDepth <= 0) { dragDepth = 0; dropShown(false); } });
window.addEventListener('drop', function (e) {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth = 0;
  dropShown(false);
  importFiles(e.dataTransfer.files);
});
document.addEventListener('change', function (e) {
  if (e.target.id !== 'import-file') return;
  importFiles(e.target.files);
  e.target.value = '';
});

$('#drop-icon').innerHTML = ic('download', 'ic-lg');
