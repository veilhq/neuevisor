/* Roadmap view: a full-width timeline of lanes, phases and milestones, then what needs attention beside the open gates.
   ADO progress fills in after the page renders; a lane or milestone opens a drilldown with its progress and items. */
var ROAD_DAY_MS = 86400000, ROAD_GATES_SHOWN = 3;
var ROAD_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
var ROAD_TYPE_ICON = { internal: 'building', external: 'globe', both: 'arrows-left-right' };
var ROAD_TYPE_LABEL = { internal: 'Internal', external: 'External', both: 'Internal and external' };
var ROAD_UNAVAILABLE = { auth: 'Live progress is unavailable: sign in with the Azure CLI (az login) or set ADO_PAT.',
  no_ado_config: 'Live progress is unavailable: the ADO org, project and team are not set.',
  ado_error: 'Live progress is unavailable: Azure DevOps could not be reached.' };
var ROAD = { v: null, opener: null };

function roadDay(s) { var p = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(String(s || '')); return p ? Date.UTC(+p[1], +p[2] - 1, p[3] ? +p[3] : 1) : NaN; }
function roadFmtDay(s) { var t = roadDay(s); if (isNaN(t)) return ''; var d = new Date(t); return ROAD_MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate() + ', ' + d.getUTCFullYear(); }
function roadFmtMonth(s) { var t = roadDay(s); if (isNaN(t)) return ''; var d = new Date(t); return ROAD_MONTHS[d.getUTCMonth()] + ' ' + d.getUTCFullYear(); }
function roadShortDay(s) { var t = roadDay(s); if (isNaN(t)) return ''; var d = new Date(t); return ROAD_MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate(); }
function roadCap(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : ''; }
function roadPlural(n, word) { return n + ' ' + word + (n === 1 ? '' : 's'); }
function roadLane(r, id) { return r.data.lanes.filter(function (l) { return l.id === id; })[0] || null; }

/* Live state: loading until the first result or while a refresh runs; the last good result keeps showing meanwhile. */
function roadLive(r) { return r.progress && r.progress.ok ? r.progress : null; }
function roadLiveState(r) { return r.loading || !r.progress ? 'loading' : r.progress.ok ? 'live' : 'error'; }

function roadSprints(r) {
  var list = (r.data.sprints || []).slice(), it = roadLive(r) && roadLive(r).iteration;
  if (it && it.start && it.end && !list.some(function (s) { return s.name === it.name; })) list.push({ name: it.name, start: it.start.slice(0, 10), end: it.end.slice(0, 10) });
  return list.sort(function (a, b) { return roadDay(a.start) - roadDay(b.start); });
}
function roadCurrentSprint(r) {
  var it = roadLive(r) && roadLive(r).iteration, list = roadSprints(r), now = roadDay(r.data.today);
  var hit = it ? list.filter(function (s) { return s.name === it.name; })[0] : null;
  return hit || list.filter(function (s) { return roadDay(s.start) <= now && now <= roadDay(s.end); })[0] || null;
}
/* Last day of the sprint after the current one; four weeks out when the plan runs short. */
function roadHorizonEnd(r) {
  var now = roadDay(r.data.today), up = roadSprints(r).filter(function (s) { return roadDay(s.end) >= now; });
  if (up.length >= 2) return roadDay(up[1].end);
  if (up.length === 1) return Math.max(roadDay(up[0].end), now + 28 * ROAD_DAY_MS);
  return now + 28 * ROAD_DAY_MS;
}
function roadPhaseNow(lane, today) {
  var now = roadDay(today), ph = lane.phases || [];
  for (var i = 0; i < ph.length; i++) if (roadDay(ph[i].start) <= now && now <= roadDay(ph[i].end)) return roadCap(ph[i].kind);
  if (!ph.length) return 'No phases';
  if (now < roadDay(ph[0].start)) return 'Not started';
  if (now > roadDay(ph[ph.length - 1].end)) return 'Past last phase';
  return 'Between phases';
}

function roadLaneProgress(r, id) { var p = roadLive(r), lp = p && p.lanes ? p.lanes[id] : null; return lp && lp.total_items ? lp : null; }
function roadLaneItems(r, id) { var p = roadLive(r); return (p && p.items && p.items[id]) || []; }
/* Planned work for a milestone: its listed stories, or the lane's plan stories due by its date; done counts when live. */
function roadWork(r, m) {
  var listed = m.stories || [], stories = r.data.plan_stories || [];
  if (!m.due && !listed.length) return null;
  var due = roadDay(m.due), now = roadDay(r.data.today), live = roadLive(r), doneIds = {};
  roadLaneItems(r, m.lane).forEach(function (it) { if (it.done) doneIds[String(it.id)] = true; });
  var planned = listed.length ? listed.map(function (id) {
    var s = stories.filter(function (x) { return String(x.ado_id) === String(id); })[0];
    return { ado_id: id, sprint_end: s ? s.sprint_end : null };
  }) : stories.filter(function (s) { return s.lane === m.lane && s.sprint_end && roadDay(s.sprint_end) <= due; });
  if (!planned.length) return null;
  var elapsed = planned.filter(function (s) { return s.sprint_end && roadDay(s.sprint_end) < now; }).length;
  var fig = live && live.milestones ? live.milestones[m.id] : null, done = null;
  if (live) done = fig ? fig.planned_done : planned.filter(function (s) { return s.ado_id != null && doneIds[String(s.ado_id)]; }).length;
  return { total: fig ? fig.planned_total : planned.length, done: done, elapsed: elapsed };
}
/* Signals per milestone: overdue, due soon, plan status or a moved plan date, and behind pace. */
function roadSignals(r, m) {
  var list = [], work = roadWork(r, m), known = !!work && work.done != null;
  var done = !!m.done || (known && work.total > 0 && work.done >= work.total);
  var untracked = !!m.vendor && !done, now = roadDay(r.data.today), due = roadDay(m.due);
  var status = (m.plan && m.plan.status) || '', planDate = m.plan && m.plan.target;
  if (!isNaN(due) && !done && !untracked) {
    if (due < now) list.push({ tone: 'danger', icon: 'circle-alert', text: known ? 'Past target, not done' : 'Past target, no completion signal' });
    else if (due <= roadHorizonEnd(r)) list.push({ tone: 'warn', icon: 'clock', text: 'Due within two sprints' });
  }
  var moved = !!(planDate && m.target_month && planDate.slice(0, 7) !== m.target_month);
  if (/slip/i.test(status)) list.push({ tone: 'danger', icon: 'trending-down', text: moved ? 'Plan slips to ' + roadFmtDay(planDate) : 'Plan says slips' });
  else if (/risk/i.test(status)) list.push({ tone: 'warn', icon: 'triangle-alert', text: moved ? 'At risk, plan lands ' + roadFmtDay(planDate) : 'Plan says at risk' });
  else if (moved) list.push({ tone: 'warn', icon: 'git-compare', text: 'Plan lands ' + roadFmtDay(planDate) });
  if (known && !done && !untracked && work.done < work.elapsed) list.push({ tone: 'warn', icon: 'gauge', text: 'Behind: ' + work.done + ' of ' + work.elapsed + ' stories from past sprints done' });
  return { list: list, work: work, done: done, untracked: untracked };
}
function roadTone(info) {
  if (info.done) return 'ok';
  var tones = info.list.map(function (s) { return s.tone; });
  return tones.indexOf('danger') >= 0 ? 'danger' : tones.indexOf('warn') >= 0 ? 'warn' : '';
}
function roadStatusText(m, info) {
  if (info.done) return 'Done';
  if (info.untracked) return 'Vendor-run, not tracked';
  if (m.plan && m.plan.status) return m.plan.status;
  return m.unscheduled ? 'To be scheduled' : 'No plan status';
}
function roadWorkText(w) { return !w ? 'No planned stories' : w.done == null ? w.total + ' planned stories' : w.done + ' of ' + w.total + ' planned stories done'; }

/* ---- Page skeleton -------------------------------------------------------------------------------------------- */
function roadZone(icon, label, count, body, countId) {
  return '<section class="dir-zone"><div class="dir-zone-label">' + ic(icon, 'ic-sm') + esc(label) +
    (count === null ? '' : '<span class="num"' + (countId ? ' id="' + countId + '"' : '') + '>' + pad2(count) + '</span>') + '</div>' + body + '</section>';
}
function roadSrcLink(src, label) {
  if (!src || !src.doc) return '';
  return '<button class="road-link" data-road-src="' + esc(src.doc) + '" data-road-heading="' + esc(src.heading || '') + '">' + ic('file-text', 'ic-sm') + esc(label) + '</button>';
}
function roadGlyphKey() {
  return ['internal', 'external', 'both'].map(function (t) { return '<span>' + ic(ROAD_TYPE_ICON[t], 'ic-sm') + esc(ROAD_TYPE_LABEL[t]) + '</span>'; }).join('') +
    '<span class="road-tone-danger">' + ic('circle-alert', 'ic-sm') + 'Overdue or slips</span>' +
    '<span class="road-tone-warn">' + ic('triangle-alert', 'ic-sm') + 'Needs attention</span>' +
    '<span class="road-tone-ok">' + ic('circle-check', 'ic-sm') + 'Done</span>';
}
function roadBodyHtml(r) {
  var d = r.data;
  return '<div class="road-status" id="road-status" role="status"></div>' +
    roadZone('route', 'Timeline', d.lanes.length, '<div class="road-keys"><div id="road-legend"></div><div class="road-glyph-key">' + roadGlyphKey() + '</div></div>' +
      '<div class="road-well"><div class="road-scroll" id="road-scroll"><div id="road-timeline"></div></div></div><div class="road-unscheduled" id="road-unscheduled"></div>') +
    '<div class="road-pair">' +
      roadZone('triangle-alert', 'Attention', 0, '<div class="road-list" id="road-attention"></div>', 'road-attn-count') +
      roadZone('circle-dashed', 'Gates', d.gates.length, '<div class="road-gates">' + roadGatesHtml(r) + '</div>') +
    '</div>';
}

/* ---- Status line ---------------------------------------------------------------------------------------------- */
function roadStatusHtml(r) {
  var st = roadLiveState(r), p = r.progress, s = roadCurrentSprint(r), html = '';
  if (s) html += '<span class="road-status-item">' + ic('clock', 'ic-sm') + '<span class="road-sprint-now">' + esc(s.name) + '</span>' + esc(roadShortDay(s.start) + ' - ' + roadShortDay(s.end)) + '</span>';
  if (st === 'loading') html += '<span class="road-status-item road-status-text">' + ic('refresh-cw', 'ic-sm') + 'Loading ADO progress...</span>';
  else if (st === 'live') html += '<span class="road-status-item road-status-text">' + ic('circle-check', 'ic-sm road-tone-ok') + esc('Live ADO progress, fetched ' + p.fetched) + '</span>';
  else html += '<span class="road-status-item road-status-text road-tone-warn">' + ic('wifi-off', 'ic-sm') + esc(ROAD_UNAVAILABLE[p.reason] || p.error || 'Live progress is unavailable.') + '</span>';
  var notes = (r.data.errors || []).concat((roadLive(r) && roadLive(r).errors) || []);
  if (notes.length) html += '<span class="road-status-item road-tone-warn" data-tooltip="' + esc(notes.join('\n')) + '">' + ic('triangle-alert', 'ic-sm') + roadPlural(notes.length, 'note') + '</span>';
  if (st !== 'loading') html += '<button class="icon-button" id="road-refresh" aria-label="Refresh ADO progress" data-tooltip="Refresh ADO progress">' + ic('refresh-cw', 'ic-sm') + '</button>';
  return html;
}

/* ---- Timeline ------------------------------------------------------------------------------------------------- */
function roadMarkerTip(m, info) {
  var lines = [m.name, 'Target: ' + roadFmtMonth(m.target_month), 'Type: ' + (ROAD_TYPE_LABEL[m.type] || 'Internal') + (m.billable ? ', billable' : ', not billable'), 'Status: ' + roadStatusText(m, info)];
  if (m.plan && m.plan.target) lines.push('Plan date: ' + roadFmtDay(m.plan.target));
  if (info.work) lines.push('Planned work: ' + roadWorkText(info.work));
  return lines.join('\n');
}
function roadTimelineLanes(r) {
  var d = r.data;
  return d.lanes.map(function (lane) {
    var lp = roadLaneProgress(r, lane.id), share = lp ? (lp.percent != null ? lp.percent / 100 : lp.done_items / lp.total_items) : null;
    var markers = d.milestones.filter(function (m) { return m.lane === lane.id && !m.unscheduled && m.due; }).map(function (m) {
      var info = roadSignals(r, m), plan = m.plan && m.plan.target, tip = roadMarkerTip(m, info);
      return { id: m.id, date: m.due, baseline: plan && plan.slice(0, 7) !== m.target_month ? plan : null, icon: ROAD_TYPE_ICON[m.type] || ROAD_TYPE_ICON.internal,
        tone: roadTone(info), tooltip: tip, ariaLabel: tip.replace(/\n/g, '. ') };
    });
    return { id: lane.id, label: lane.capability, spans: lane.phases || [], progress: share, markers: markers,
      sub: share != null ? Math.round(share * 100) + '% done, ' + lp.done_items + '/' + lp.total_items + ' items' : roadPhaseNow(lane, d.today) };
  });
}
function roadMonthCount(dom) {
  var a = roadDay(dom && dom.start), b = roadDay(dom && dom.end);
  if (isNaN(a) || isNaN(b)) return 12;
  var s = new Date(a), e = new Date(b);
  return Math.max(1, (e.getUTCFullYear() - s.getUTCFullYear()) * 12 + e.getUTCMonth() - s.getUTCMonth() + 1);
}
function roadSwapIcons(node) {
  $$('i[data-lucide]', node).forEach(function (i) { i.outerHTML = ic(i.getAttribute('data-lucide'), 'ic-sm'); });
}
function roadMonthStarts(sc) { return $$('.viz-timeline-month', sc).map(function (t) { return t.getBoundingClientRect().left; }); }
/* Slides phase labels and quarter headers that start under the pinned names back into view. */
function roadKeepLabels(sc) {
  var name = sc && $('.viz-timeline-lane .viz-timeline-name', sc);
  if (!name) return;
  var edge = sc.getBoundingClientRect().left + name.offsetWidth - 1;
  var anchor = roadMonthStarts(sc).filter(function (x) { return x >= edge; })[0];
  $$('.viz-timeline-span', sc).forEach(function (span) {
    var label = $('.viz-timeline-span-label', span);
    if (!label) return;
    var rect = span.getBoundingClientRect();
    var shift = rect.left < edge && anchor != null ? anchor - rect.left : 0;
    shift = Math.max(0, Math.min(shift, rect.width - label.offsetWidth));
    label.style.transform = shift ? 'translateX(' + Math.round(shift) + 'px)' : '';
  });
  $$('.viz-timeline-quarter', sc).forEach(function (cell) {
    var left = cell.getBoundingClientRect().left;
    cell.style.paddingLeft = left < edge ? Math.round(edge - left) + 'px' : '';
  });
}
/* Opens the chart on the month before today's, once per visit. */
function roadScrollToToday(r) {
  var sc = $('#road-scroll'), rule = sc && $('.viz-timeline-today', sc), name = sc && $('.viz-timeline-lane .viz-timeline-name', sc);
  if (!sc || !name) return;
  if (!sc.roadBound) {
    sc.roadBound = true;
    var pending = false;
    sc.addEventListener('scroll', function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; roadKeepLabels(sc); });
    });
  }
  if (rule && !r.scrolled) {
    r.scrolled = true;
    var at = rule.getBoundingClientRect().left, starts = roadMonthStarts(sc).filter(function (x) { return x <= at; });
    var target = starts.length > 1 ? starts[starts.length - 2] : (starts[0] || at);
    sc.scrollLeft = Math.max(0, sc.scrollLeft + target - (sc.getBoundingClientRect().left + name.offsetWidth));
  }
  roadKeepLabels(sc);
}
function roadPaintTimeline(r) {
  var d = r.data, box = $('#road-timeline');
  if (!box) return;
  var cur = roadCurrentSprint(r);
  box.style.setProperty('--road-months', roadMonthCount(d.domain));
  HvViz.timeline(box, { domain: d.domain, today: d.today, phaseKinds: d.phase_kinds, lanes: roadTimelineLanes(r),
    bands: roadSprints(r).map(function (s) { return { start: s.start, end: s.end, label: s.name, current: !!cur && cur.name === s.name }; }),
    emptyMessage: 'No lanes with phases in the roadmap docs.',
    onLaneClick: function (id) { openRoadDetail(r, id, null); },
    onMarkerClick: function (id, ms) { openRoadDetail(r, id, ms); } });
  roadSwapIcons(box);
  requestAnimationFrame(function () { roadScrollToToday(r); });
}

/* ---- Attention, unscheduled and gates ------------------------------------------------------------------------- */
function roadAttentionHtml(r) {
  var rows = [];
  r.data.milestones.forEach(function (m) {
    var info = roadSignals(r, m);
    if (!info.list.length) return;
    var at = roadDay(m.due);
    if (isNaN(at)) at = roadDay(m.plan && m.plan.target);
    rows.push({ m: m, info: info, at: isNaN(at) ? Infinity : at });
  });
  rows.sort(function (a, b) { return a.at - b.at; });
  r.attention = rows.length;
  if (!rows.length) return '<div class="road-empty">' + ic('circle-check', 'ic-sm') + 'Nothing needs attention.</div>';
  return rows.map(function (row) {
    var m = row.m, lane = roadLane(r, m.lane), tone = roadTone(row.info) || 'muted';
    var reasons = row.info.list.map(function (s) { return '<span class="road-reason road-tone-' + s.tone + '">' + esc(s.text) + '</span>'; }).join('');
    return '<button class="road-row road-attn-row" data-road-lane="' + esc(m.lane) + '" data-road-ms="' + esc(m.id) + '">' +
      ic(tone === 'danger' ? 'circle-alert' : 'triangle-alert', 'road-tone-' + tone) +
      '<span class="road-row-body"><span class="road-row-title">' + esc(m.name) + '</span><span class="road-row-sub">' + esc(lane ? lane.capability : m.lane) + '</span>' +
      '<span class="road-row-sub road-reasons">' + reasons + '</span></span>' +
      '<span class="road-row-side">' + esc(m.due ? roadFmtMonth(m.target_month) : 'Unscheduled') + '</span></button>';
  }).join('');
}
function roadUnscheduledHtml(r) {
  return r.data.lanes.map(function (lane) {
    var list = r.data.milestones.filter(function (m) { return m.lane === lane.id && (m.unscheduled || !m.due); });
    if (!list.length) return '';
    return '<div class="road-group"><div class="road-group-head"><h3 class="road-group-title">' + esc(lane.capability) + ': to be scheduled</h3></div><div class="road-list">' +
      list.map(function (m) {
        return '<button class="road-row" data-road-lane="' + esc(lane.id) + '" data-road-ms="' + esc(m.id) + '">' + ic(ROAD_TYPE_ICON[m.type] || ROAD_TYPE_ICON.internal, 'ic-sm road-tone-muted') +
          '<span class="road-row-body"><span class="road-row-title">' + esc(m.name) + '</span><span class="road-row-sub">' + esc((ROAD_TYPE_LABEL[m.type] || 'Internal') + (m.billable ? ', billable' : '')) + '</span></span>' +
          '<span class="road-row-side road-tone-muted">' + ic('circle-dashed', 'ic-sm') + '</span></button>';
      }).join('') + '</div></div>';
  }).join('');
}
/* Orders "needed by" text: Now, then by phase number (design before build), then the rest. */
function roadGateRank(g) {
  var t = String(g.needed_by || '');
  if (!t) return 1000;
  if (/^now\b/i.test(t)) return -1;
  if (/^later\b/i.test(t)) return 900;
  var ph = /phase\s+(\d+)([a-z]?)/i.exec(t);
  if (!ph) return 500;
  var rank = +ph[1] * 10 + (ph[2] ? ph[2].toLowerCase().charCodeAt(0) - 96 : 0);
  return /design/i.test(t) || /^before/i.test(t) ? rank - 0.5 : rank;
}
function roadGatesHtml(r) {
  var gates = r.data.gates, order = [], groups = {};
  if (!gates.length) return '<div class="road-empty">' + ic('circle-check', 'ic-sm') + 'No open gates or questions.</div>';
  gates.forEach(function (g, i) {
    if (!groups[g.group]) { groups[g.group] = []; order.push(g.group); }
    groups[g.group].push({ g: g, i: i });
  });
  order.sort(function (a, b) { return (a === 'Roadmap' ? 0 : 1) - (b === 'Roadmap' ? 0 : 1); });
  return order.map(function (name) {
    var rows = groups[name].sort(function (a, b) { return (roadGateRank(a.g) - roadGateRank(b.g)) || (a.i - b.i); });
    var html = rows.map(function (row) {
      var g = row.g, side = g.needed_by ? 'Needed by ' + g.needed_by : (g.owner ? 'Owner: ' + g.owner : '');
      return '<div class="road-row road-row-static"><span class="status-chip status-chip-outlined-muted">' + esc(g.id) + '</span>' +
        '<span class="road-row-body"><span class="road-row-title">' + esc(g.text) + '</span>' + (g.blocks ? '<span class="road-row-sub">Blocks ' + esc(g.blocks) + '</span>' : '') + '</span>' +
        '<span class="road-row-side">' + esc(side) + '</span></div>';
    });
    var extra = html.length - ROAD_GATES_SHOWN;
    var list = extra > 0 ? html.slice(0, ROAD_GATES_SHOWN).join('') + '<div class="road-list" hidden>' + html.slice(ROAD_GATES_SHOWN).join('') + '</div>' +
      '<button class="road-more" aria-expanded="false" data-more="' + extra + '">' + ic('chevron-down', 'ic-sm') + '<span>' + extra + ' more...</span></button>' : html.join('');
    return '<div class="road-group"><div class="road-group-head"><h3 class="road-group-title">' + esc(name) + '<span class="road-count">' + pad2(rows.length) + '</span></h3>' +
      roadSrcLink(rows[0].g.source, 'Source') + '</div><div class="road-list">' + list + '</div></div>';
  }).join('');
}
function roadToggleMore(btn) {
  var open = btn.getAttribute('aria-expanded') !== 'true';
  btn.previousElementSibling.hidden = !open;
  btn.setAttribute('aria-expanded', String(open));
  $('span', btn).textContent = open ? 'Show fewer' : btn.getAttribute('data-more') + ' more...';
}

/* ---- Drilldown ------------------------------------------------------------------------------------------------ */
function roadDetailOpen() { var el = $('#road-overlay'); return !!el && overlayShown(el); }
function closeRoadDetail() {
  if (!roadDetailOpen()) return;
  hideOverlay($('#road-overlay'));
  var back = ROAD.opener;
  ROAD.opener = null;
  if (back && document.body.contains(back) && back.focus) back.focus();
}
function roadItemGroup(it) {
  if (!it.in_ado) return 'missing';
  if (it.done) return 'done';
  return /^(new|to do|proposed|approved)$/i.test(it.state || '') ? 'new' : 'active';
}
/* Planned completion order: sprint, then the story plan's order, then id; unscheduled items last. */
function roadPlannedOrder(r) {
  var rank = {};
  (r.data.plan_stories || []).forEach(function (s, i) { if (s.ado_id != null && s.ado_id !== '') rank[String(s.ado_id)] = i; if (s.id) rank[String(s.id)] = i; });
  function sprint(it) { var p = String(it.iteration || '').split(/[\\\/]/); return p[p.length - 1]; }
  return function (a, b) {
    var sa = sprint(a), sb = sprint(b);
    if (sa !== sb) return !sa ? 1 : !sb ? -1 : (sa < sb ? -1 : 1);
    var ra = rank[String(a.id)], rb = rank[String(b.id)];
    if (ra != null || rb != null) { if (ra == null) return 1; if (rb == null) return -1; if (ra !== rb) return ra - rb; }
    return String(a.id).localeCompare(String(b.id), undefined, { numeric: true });
  };
}
function roadItemRow(it) {
  var pts = it.points != null && it.points !== '', tip = it.title + (it.drift ? ' - plan: ' + it.planned + ', board: ' + it.iteration : '');
  var inner = '<span class="road-item-id">' + esc(it.in_ado ? '#' + it.id : it.id) + '</span>' +
    '<span class="road-item-title">' + (/bug/i.test(it.type || '') ? ic('bug', 'ic-sm') : '') + '<span class="road-item-text">' + esc(it.title) + '</span></span>' +
    '<span class="road-item-pts">' + (pts ? esc(it.points + ' pts') : '') + '</span>' +
    (it.drift ? '<span class="road-item-sprint road-tone-warn">' + ic('calendar-x', 'ic-sm') + esc(it.iteration || '') + '</span>' : '<span class="road-item-sprint">' + esc(it.iteration || '') + '</span>');
  if (it.in_ado && it.url) return '<a class="road-item" href="' + esc(it.url) + '" data-tooltip="' + esc(tip) + '">' + inner + '</a>';
  return '<div class="road-item" data-tooltip="' + esc(tip) + '">' + inner + '</div>';
}
function roadBar(pct) { return '<span class="progress-track"><span class="progress-fill" data-width="' + Math.max(0, Math.min(100, pct || 0)) + '"></span></span>'; }
function roadDetailProgress(r, lane) {
  var lp = roadLaneProgress(r, lane.id), st = roadLiveState(r);
  if (lp) return '<div class="road-stat"><span class="road-stat-num">' + (lp.percent == null ? '-' : lp.percent + '%') + '</span><span>' + lp.done_items + '/' + lp.total_items + ' items</span>' +
    '<span>' + lp.done_points + '/' + lp.total_points + ' points</span></div>' + (lp.percent == null ? '' : roadBar(lp.percent));
  if (st === 'live') return '<div class="road-stat">No ADO Feature items or planned stories for this capability.</div>';
  return '<div class="road-stat">' + ic('wifi-off', 'ic-sm') + 'Live ADO progress is unavailable' + (st === 'loading' ? ' until loading finishes.' : '.') + '</div>';
}
function roadDetailMilestones(r, lane, focus) {
  var list = r.data.milestones.filter(function (m) { return m.lane === lane.id; });
  if (!list.length) return '<div class="road-empty">No milestones for this capability.</div>';
  return list.map(function (m) {
    var info = roadSignals(r, m), tone = roadTone(info) || 'muted', w = info.work;
    var lines = ['<span>Target: ' + esc(m.due ? roadFmtMonth(m.target_month) + ' (due ' + roadFmtDay(m.due) + ')' : 'To be scheduled') + '</span>',
      '<span>' + esc((ROAD_TYPE_LABEL[m.type] || 'Internal') + (m.billable ? ', billable' : ', not billable')) + '</span>',
      '<span>Status: <span class="road-tone-' + tone + '">' + esc(roadStatusText(m, info)) + '</span></span>'];
    if (m.plan) lines.push('<span>Plan: ' + esc(m.plan.names.join('; ')) + (m.plan.target ? ' - ' + esc(roadFmtDay(m.plan.target)) : '') + '</span>');
    lines.push('<span>Planned work: ' + esc(roadWorkText(w)) + '</span>');
    if (w && w.done != null && w.total) lines.push(roadBar(w.done / w.total * 100));
    info.list.forEach(function (s) { lines.push('<span class="road-reason road-tone-' + s.tone + '">' + ic(s.icon, 'ic-sm') + esc(s.text) + '</span>'); });
    var side = w && w.done != null ? w.done + '/' + w.total : (m.due ? roadFmtMonth(m.target_month) : 'TBS');
    return '<details class="road-ms" data-ms="' + esc(m.id) + '"' + (m.id === focus ? ' open' : '') + '><summary>' +
      ic(info.done ? 'circle-check' : ROAD_TYPE_ICON[m.type] || ROAD_TYPE_ICON.internal, 'ic-sm road-tone-' + tone) +
      '<span class="road-row-title">' + esc(m.name) + '</span><span class="road-row-side">' + esc(side) + '</span></summary><div class="road-ms-body">' + lines.join('') + '</div></details>';
  }).join('');
}
function roadDetailItems(r, lane) {
  var st = roadLiveState(r);
  if (!roadLive(r)) return { tabs: '', html: '<div class="road-empty">' + ic('wifi-off', 'ic-sm') + 'Live ADO items are unavailable' + (st === 'loading' ? ' until loading finishes.' : '.') + '</div>' };
  var b = { active: [], 'new': [], done: [], missing: [] };
  roadLaneItems(r, lane.id).forEach(function (it) { b[roadItemGroup(it)].push(it); });
  var names = [['active', 'Active'], ['new', 'New'], ['done', 'Done'], ['missing', 'Not in ADO']].filter(function (p) { return b[p[0]].length; });
  if (!names.length) return { tabs: '', html: '<div class="road-empty">No ADO items under this capability.</div>' };
  var order = roadPlannedOrder(r);
  return {
    tabs: '<div class="segmented" role="group" aria-label="ADO item status" style="--segment-count: ' + names.length + '">' + names.map(function (p, i) {
      return '<button class="segmented-option" data-bucket="' + p[0] + '" aria-pressed="' + (i ? 'false' : 'true') + '">' + p[1] + ' ' + b[p[0]].length + '</button>';
    }).join('') + '</div>',
    html: names.map(function (p, i) { return '<div class="road-items" data-bucket="' + p[0] + '"' + (i ? ' hidden' : '') + '>' + b[p[0]].slice().sort(order).map(roadItemRow).join('') + '</div>'; }).join('')
  };
}
function roadDetailHtml(r, lane, focus) {
  var items = roadDetailItems(r, lane), feats = (lane.features || []).length ? 'ADO Feature ' + lane.features.join(', ') : 'No ADO Feature';
  return '<div class="road-detail-head"><div><h2 class="road-detail-title" id="road-detail-title">' + esc(lane.capability) + '</h2>' +
      '<div class="road-chip-row"><span class="status-chip status-chip-outlined-accent">' + esc(roadPhaseNow(lane, r.data.today)) + '</span>' +
      '<span class="status-chip status-chip-outlined-muted">' + esc(feats) + '</span></div></div>' +
      '<button class="icon-button" id="road-detail-close" aria-label="Close" data-tooltip="Close">' + ic('x', 'ic-sm') + '</button></div>' +
    '<div class="road-detail-body">' +
      '<div class="road-detail-section"><h3 class="road-detail-label">Progress</h3>' + roadDetailProgress(r, lane) + '</div>' +
      '<div class="road-detail-section"><h3 class="road-detail-label">Milestones</h3><div>' + roadDetailMilestones(r, lane, focus) + '</div></div>' +
      '<div class="road-detail-section"><div class="road-items-head"><h3 class="road-detail-label">ADO items</h3>' + items.tabs + '</div>' + items.html + '</div>' +
      '<div class="road-detail-section"><h3 class="road-detail-label">Source</h3><div>' + roadSrcLink(lane.source, lane.source ? lane.source.doc.split('/').pop() + (lane.source.heading ? ' - ' + lane.source.heading : '') : '') + '</div></div>' +
    '</div>';
}
function openRoadDetail(r, laneId, msId) {
  var lane = roadLane(r, laneId), panel = $('#road-panel');
  if (!lane || !panel) return;
  if (!roadDetailOpen()) ROAD.opener = document.activeElement;
  panel.style.minHeight = '';
  panel.innerHTML = roadDetailHtml(r, lane, msId);
  showOverlay($('#road-overlay'));
  requestAnimationFrame(function () { $$('.progress-fill[data-width]', panel).forEach(function (f) { f.style.width = f.getAttribute('data-width') + '%'; }); });
  var focus = msId ? $('.road-ms[open] > summary', panel) : null;
  if (focus) focus.scrollIntoView({ block: 'nearest' });
  (focus || $('#road-detail-close')).focus();
}
function roadPickBucket(opt) {
  var panel = $('#road-panel'), track = opt.closest('.segmented'), key = opt.getAttribute('data-bucket');
  if (!panel.style.minHeight) panel.style.minHeight = panel.offsetHeight + 'px';
  $$('.segmented-option', track).forEach(function (o, i) {
    var on = o === opt;
    o.setAttribute('aria-pressed', on ? 'true' : 'false');
    if (on) track.style.setProperty('--segment-index', i);
  });
  $$('.road-items[data-bucket]', panel).forEach(function (l) { l.hidden = l.getAttribute('data-bucket') !== key; });
}

/* ---- Paint and mount ------------------------------------------------------------------------------------------ */
function roadStats(r) {
  var d = r.data;
  setViewStats(dirStat(pad2(d.lanes.length), 'Lanes') + dirStat(pad2(d.milestones.length), 'Milestones') + dirStat(pad2(r.attention || 0), 'Attention') + dirStat(pad2(d.gates.length), 'Gates'));
}
/* Repaints the parts that depend on live progress; the scroller and gates stay in place. */
function roadRenderLive(r) {
  var status = $('#road-status'), attn = $('#road-attention'), un = $('#road-unscheduled'), count = $('#road-attn-count');
  if (status) status.innerHTML = roadStatusHtml(r);
  if (attn) attn.innerHTML = roadAttentionHtml(r);
  if (count) count.textContent = pad2(r.attention);
  if (un) un.innerHTML = roadUnscheduledHtml(r);
  roadPaintTimeline(r);
  roadStats(r);
}
function roadLoadLive(v) {
  var r = v.road;
  r.loading = true;
  var status = $('#road-status');
  if (status) status.innerHTML = roadStatusHtml(r);
  bridge('roadmap_progress').then(function (p) {
    if (!viewLive(v)) return;
    r.loading = false;
    r.progress = p || { ok: false, reason: 'ado_error' };
    roadRenderLive(r);
  });
}
function roadMount(host, v) {
  v.road = { data: null, progress: null, loading: false, scrolled: false, attention: 0 };
  ROAD.v = v;
  host.innerHTML = viewNote('clock', 'Reading the roadmap docs...');
  bridge('roadmap_data').then(function (d) {
    if (!viewLive(v)) return;
    if (!d || !d.ok) { host.innerHTML = viewNote('circle-alert', d && d.reason === 'not_configured' ? 'The roadmap is not configured.' : 'The roadmap could not be read.'); return; }
    v.road.data = d;
    host.innerHTML = roadBodyHtml(v.road);
    HvViz.legend($('#road-legend'), d.phase_kinds.map(function (k) { return { label: roadCap(k), color: HvViz.timelinePhaseColor(d.phase_kinds, k) }; }));
    roadRenderLive(v.road);
    roadLoadLive(v);
  });
}
VIEWS.roadmap.mount = roadMount;

document.addEventListener('click', function (e) {
  var t = e.target;
  if (t.id === 'road-overlay' || t.closest('#road-detail-close')) { closeRoadDetail(); return; }
  var src = t.closest('[data-road-src]');
  if (src) { openDoc(src.getAttribute('data-road-src'), null, src.getAttribute('data-road-heading') || null); return; }
  var opt = t.closest('#road-panel .segmented-option');
  if (opt) { roadPickBucket(opt); return; }
  var v = ROAD.v;
  if (!v || !viewLive(v) || !v.road.data) return;
  var more = t.closest('.road-more');
  if (more) { roadToggleMore(more); return; }
  if (t.closest('#road-refresh')) { roadLoadLive(v); return; }
  var row = t.closest('[data-road-lane]');
  if (row) openRoadDetail(v.road, row.getAttribute('data-road-lane'), row.getAttribute('data-road-ms'));
});
