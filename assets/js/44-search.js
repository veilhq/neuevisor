/* Hybrid search: catalog and keyword at once, a semantic group when the service says semantic, catalog-only when offline. */
function cbFetch(seq, q) {
  if (!q || q.charAt(0) === '>') return;
  bridge('search_local', q).then(function (data) {
    if (seq !== CB.seq || !data) return;
    CB.local = { q: q, data: data }; cbRender();
  });
  bridge('search_keyword', q).then(function (res) {
    if (seq !== CB.seq || !res || !res.hits) return;
    CB.kw = { q: q, hits: res.hits }; cbRender();
  });
  if (q.length < 3) return;
  bridge('search_semantic', q).then(function (res) {
    if (seq !== CB.seq || !res) return;
    CB.sem = { q: q, mode: res.mode, state: res.state, hits: res.hits || [] }; cbRender();
  });
}

function normHeading(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(); }
/* The outline id of the section a search hit matched, or null. */
function sectionAnchor(doc, section) {
  var want = normHeading(section), hit = (doc.outline || []).filter(function (o) { return normHeading(o.title) === want; })[0];
  return want && hit ? hit.id : null;
}
