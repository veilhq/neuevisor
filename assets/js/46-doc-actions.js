/* Registry entries for editing, creating and organizing documents, plus the scratch journal. */
var NEW_KINDS = {
  'work-item': { label: 'New work item', icon: 'clipboard-list' },
  idea: { label: 'New idea', icon: 'lightbulb' },
  research: { label: 'New research doc', icon: 'flask' }
};

function needPath(run) {
  return function () {
    var p = targetPath();
    if (!p) { notify('Open a document first', 'info'); return; }
    run(p);
  };
}

function createDoc(kind, title) {
  bridge('create_doc', kind, title.trim()).then(function (res) {
    if (!res || res.error || !res.path) { notify(failText(res, 'Could not create the document'), 'error'); return; }
    notify('Created ' + res.title, 'success');
    loadCatalog().then(function () { openDoc(res.path); });
  });
}
function newDoc(kind) {
  var k = NEW_KINDS[kind];
  openDialog({
    title: k.label, hint: 'Give it a title. The template fills in the rest.',
    input: { placeholder: 'Title', label: 'Title' },
    validate: function (v) { return v.trim() ? '' : 'A title is required'; },
    buttons: [{ label: 'Create', primary: true, run: function (v) { createDoc(kind, v); } }, { label: 'Cancel', cancel: true }]
  });
}

/* Today's journal opens in the editor with a time-stamped entry started at the end. */
function openScratch() {
  bridge('open_scratch').then(function (res) {
    if (!res || res.error) { notify(failText(res, 'Could not open the scratch journal'), 'error'); return; }
    loadCatalog().then(function () {
      var begin = function () { return openDoc(res.path).then(function () { return S.path === res.path ? startEdit(res.entry) : null; }); };
      if (!editGuard(begin)) begin();
    });
  });
}

act('edit', 'Edit the document', 'pencil', ['e'], function () { startEdit(); }, { group: 'Reader' });
act('save', 'Save the document', 'check', ['Ctrl+s'], function () { if (S.edit) saveEdit(); }, { group: 'Reader' });
act('new-work', NEW_KINDS['work-item'].label, NEW_KINDS['work-item'].icon, [], function () { newDoc('work-item'); }, { group: 'Create' });
act('new-idea', NEW_KINDS.idea.label, NEW_KINDS.idea.icon, [], function () { newDoc('idea'); }, { group: 'Create' });
act('new-research', NEW_KINDS.research.label, NEW_KINDS.research.icon, [], function () { newDoc('research'); }, { group: 'Create' });
act('scratch', 'Open today\'s scratch journal', 'notebook-pen', ['`'], openScratch, { group: 'Create' });
act('import', 'Import a markdown file', 'arrow-up-right', [], function () { var f = $('#import-file'); if (f) f.click(); }, { group: 'Create' });
act('set-status', 'Set status', 'circle-dashed', [], needPath(setStatusFor), { group: 'Organize' });
act('edit-tags', 'Edit tags', 'tag', [], needPath(editTagsFor), { group: 'Organize' });
act('move-done', 'Move to done', 'circle-check', [], needPath(moveDoneFor), { group: 'Organize' });
act('delete-doc', 'Delete the document', 'trash', [], needPath(deleteFor), { group: 'Organize' });
