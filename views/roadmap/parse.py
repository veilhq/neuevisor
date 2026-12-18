"""Parsers for the roadmap, story plan and PRD documents."""

import re
from datetime import date

from . import markdown as md
from .markdown import cell, clean_cell, col, is_struck

PHASE_KINDS = ["plan", "development", "testing", "maintain"]
ROADMAP_HEADING = r"^FY\d+ Roadmap"
_STATUS_RANK = {"slips": 3, "at risk": 2, "on track": 1}


def find_table(tables, required, h2_pattern=None, h3=None):
    """First table whose header has every required column and matching headings."""
    for table in tables:
        h2 = table["headings"].get(2, "")
        if h2_pattern and not re.search(h2_pattern, h2):
            continue
        if h3 and table["headings"].get(3, "") != h3:
            continue
        if all(col(table["header"], name) is not None for name in required):
            return table
    return None


def lane_for(name: str, lanes: list, keywords: dict):
    """Lane id for a capability or feature name: configured keywords, then name containment."""
    lowered = clean_cell(name).lower()
    if not lowered:
        return None
    for lane_id, pattern in keywords.items():
        if re.search(pattern, lowered):
            return lane_id
    for lane in lanes:
        cap = lane["capability"].lower()
        if cap in lowered or lowered in cap:
            return lane["id"]
    for lane in lanes:
        words = lane["capability"].lower().split()
        if words and re.search(r"\b%s\b" % re.escape(words[0]), lowered):
            return lane["id"]
    return None


def parse_phases(tables, source_doc, keywords, errors):
    """Lanes from the Phases table, in table order."""
    table = find_table(tables, ["Capability", "Plan", "Development"], ROADMAP_HEADING, "Phases")
    if table is None:
        errors.append("No Phases table in %s" % source_doc)
        return []
    header = table["header"]
    cols = {k: col(header, k.title() if k != "feature" else "ADO Feature") for k in ("capability", *PHASE_KINDS, "feature")}
    source = {"doc": source_doc, "heading": table["headings"].get(2, "")}
    lanes, seen = [], set()
    for row in table["rows"]:
        capability = clean_cell(cell(row, cols["capability"]))
        if not capability:
            continue
        lane_id = md.slug(capability)
        for key, pattern in keywords.items():
            if re.search(pattern, capability.lower()) and key not in seen:
                lane_id = key
                break
        seen.add(lane_id)
        phases = []
        for kind in PHASE_KINDS:
            raw = cell(row, cols[kind])
            parsed = md.parse_phase_range(raw)
            if parsed is None:
                if clean_cell(raw) not in ("", "-"):
                    errors.append("Unreadable %s phase '%s' for %s" % (kind, clean_cell(raw), capability))
                continue
            start, end, open_ended = parsed
            phases.append({"kind": kind, "start": start, "end": end, "open": open_ended})
        features = [int(n) for n in re.findall(r"\d+", clean_cell(cell(row, cols["feature"])))]
        lanes.append({"id": lane_id, "capability": capability, "features": features,
                      "phases": phases, "source": source})
    return lanes


def parse_plan_milestones(tables):
    """Story plan milestone rows by name: {name: {target, status, feature}}."""
    found = {}
    for table in tables:
        header = table["header"]
        if table["headings"].get(2, "") != "Feature targets":
            continue
        name_col, target_col, status_col = col(header, "Milestone"), col(header, "Target"), col(header, "Status")
        if name_col is None or target_col is None:
            continue
        for row in table["rows"]:
            name = clean_cell(cell(row, name_col))
            if name:
                found[name] = {"target": md.parse_plan_target(cell(row, target_col)),
                               "status": clean_cell(cell(row, status_col)),
                               "feature": table["headings"].get(3, "")}
    return found


def _join_plan(text, plan_milestones, name, errors):
    names = [part.strip() for part in text.split(";") if part.strip()]
    if not names:
        return None
    targets, statuses = [], []
    for plan_name in names:
        plan = plan_milestones.get(plan_name)
        if plan is None:
            errors.append("Milestone '%s' names unknown plan milestone '%s'" % (name, plan_name))
            continue
        if plan["target"]:
            targets.append(plan["target"])
        if plan["status"]:
            statuses.append(plan["status"])
    status = max(statuses, key=lambda s: _STATUS_RANK.get(s.lower(), 0)) if statuses else ""
    return {"names": names, "target": max(targets).isoformat() if targets else None, "status": status}


def _milestone(row, cols, lane_id, index, plan_milestones, source, errors):
    name = clean_cell(cell(row, cols["name"]))
    target_text = clean_cell(cell(row, cols["target"]))
    month = md.parse_month(target_text)
    if month is None and target_text.lower() != "to be scheduled":
        errors.append("Unreadable target '%s' for milestone '%s'" % (target_text, name))
    kind = clean_cell(cell(row, cols["type"])).lower()
    return {
        "id": "%s-%d" % (lane_id, index), "lane": lane_id, "name": name,
        "target_month": "%04d-%02d" % month if month else None,
        "due": md.last_day(*month).isoformat() if month else None,
        "unscheduled": month is None,
        "type": kind if kind in ("internal", "external", "both") else "internal",
        "billable": clean_cell(cell(row, cols["billable"])).lower() in ("yes", "y", "$", "true"),
        "plan": _join_plan(clean_cell(cell(row, cols["plan"])), plan_milestones, name, errors),
        "vendor": clean_cell(cell(row, cols["owner"])).lower() == "vendor",
        "done": clean_cell(cell(row, cols["status"])).lower() == "done",
        "stories": [int(n) for n in re.findall(r"\d+", clean_cell(cell(row, cols["stories"])))],
        "source": source,
    }


def parse_milestones(tables, lanes, plan_milestones, source_doc, keywords, errors):
    """Milestone rows joined to story plan milestones by the Plan milestone column."""
    table = find_table(tables, ["Capability", "Milestone", "Target"], ROADMAP_HEADING, "Milestones")
    if table is None:
        errors.append("No Milestones table in %s" % source_doc)
        return []
    header = table["header"]
    cols = {key: col(header, name) for key, name in (
        ("capability", "Capability"), ("name", "Milestone"), ("target", "Target"), ("type", "Type"),
        ("billable", "Billable"), ("plan", "Plan milestone"), ("owner", "Owner"),
        ("status", "Status"), ("stories", "Stories"))}
    by_capability = {lane["capability"]: lane["id"] for lane in lanes}
    source = {"doc": source_doc, "heading": table["headings"].get(2, "")}
    counters, milestones = {}, []
    for row in table["rows"]:
        capability = clean_cell(cell(row, cols["capability"]))
        if not capability or not clean_cell(cell(row, cols["name"])):
            continue
        lane_id = by_capability.get(capability)
        if lane_id is None:
            lane_id = lane_for(capability, lanes, keywords) or md.slug(capability)
            errors.append("Milestone '%s' names capability '%s' with no phase row"
                          % (clean_cell(cell(row, cols["name"])), capability))
        counters[lane_id] = counters.get(lane_id, 0) + 1
        milestones.append(_milestone(row, cols, lane_id, counters[lane_id], plan_milestones, source, errors))
    return milestones


def parse_sprints(text: str):
    """Sprints from '### Sprint NN (YYYY-MM-DD to YYYY-MM-DD)' headings; NN may be a block like 30-31."""
    pattern = re.compile(r"^###\s+Sprint\s+(\d+(?:-\d+)?)\s*\((\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})\)", re.M)
    sprints = [{"name": "Sprint %s" % m.group(1), "start": m.group(2), "end": m.group(3)}
               for m in pattern.finditer(text)]
    return sorted(sprints, key=lambda s: s["start"])


def _sprint_name(text):
    match = re.search(r"\bS(?:print)?\s*(\d+(?:-\d+)?)\b", clean_cell(text), re.I)
    return "Sprint %s" % match.group(1) if match else ""


def _story_lane(h2, h3, row, header, lanes, keywords):
    if h2 == "Feature targets":
        return lane_for(h3, lanes, keywords)
    return lane_for(clean_cell(cell(row, col(header, "Feature"))), lanes, keywords)


def parse_plan_stories(tables, sprints, lanes, keywords, errors):
    """Plan stories from feature story tables, then extras from the sprint tables."""
    by_name = {s["name"]: s for s in sprints}
    stories = {}
    for table in tables:
        h2, h3, header = table["headings"].get(2, ""), table["headings"].get(3, ""), table["header"]
        id_col, story_col = col(header, "ID"), col(header, "Story")
        if id_col is None or story_col is None or h2 not in ("Feature targets", "Stories by sprint"):
            continue
        sprint_col = col(header, "Suggested sprint") if h2 == "Feature targets" else None
        for row in table["rows"]:
            story_id = clean_cell(cell(row, id_col))
            if not story_id or story_id in stories:
                continue
            lane = _story_lane(h2, h3, row, header, lanes, keywords)
            if lane is None:
                errors.append("Plan story %s has no lane" % story_id)
                continue
            sprint = _sprint_name(cell(row, sprint_col)) if sprint_col is not None else _sprint_name(h3)
            plan = by_name.get(sprint, {})
            stories[story_id] = {
                "id": story_id, "ado_id": int(story_id) if story_id.isdigit() else None,
                "title": clean_cell(cell(row, story_col)), "lane": lane, "sprint": sprint,
                "sprint_start": plan.get("start"), "sprint_end": plan.get("end"),
                "points": md.parse_points(cell(row, col(header, "Pts"))),
            }
    return list(stories.values())


def parse_roadmap_gates(tables, source_doc):
    """Open rows of the roadmap's Decisions and Gates table."""
    table = find_table(tables, ["Item", "Blocks"], "Decisions and Gates")
    if table is None:
        return []
    header = table["header"]
    status_cols = [i for i, name in enumerate(header) if "status" in name.lower()]
    status_col = status_cols[-1] if status_cols else None
    source = {"doc": source_doc, "heading": table["headings"].get(2, "")}
    gates = []
    for number, row in enumerate(table["rows"], start=1):
        if not clean_cell(cell(row, status_col)).lower().startswith("open"):
            continue
        item = clean_cell(cell(row, col(header, "Item")))
        match = re.match(r"^([A-Z][\w-]*\s+Q\d+)\b:?\s*(.*)$", item)
        gate_id, text = (match.group(1), match.group(2) or item) if match else ("Gate %d" % number, item)
        gates.append({"group": "Roadmap", "id": gate_id, "text": text, "needed_by": "", "owner": "",
                      "blocks": clean_cell(cell(row, col(header, "Blocks"))), "source": source})
    return gates


def _prd_open(row, cols, raw_q, question):
    if is_struck(raw_q):
        return False
    if cols["status"] is not None:
        return clean_cell(cell(row, cols["status"])).lower() != "decided"
    return not re.search(r"\b(Resolved|Decided)\b", question)


def parse_prd_gates(text, rel, prefix):
    """Open questions from a PRD's '# | Question' table."""
    title = re.search(r"^#\s+(.+)$", text, re.M)
    group = clean_cell(title.group(1)) if title else rel
    gates = []
    for table in md.read_tables(text):
        header = table["header"]
        cols = {"num": col(header, "#"), "q": col(header, "Question"), "status": col(header, "Status"),
                "owner": col(header, "Owner"), "needed": col(header, "Needed by")}
        if cols["num"] is None or cols["q"] is None:
            continue
        heading = table["headings"][max(table["headings"])] if table["headings"] else ""
        for row in table["rows"]:
            raw_q = cell(row, cols["q"])
            question = clean_cell(raw_q)
            number = clean_cell(cell(row, cols["num"]))
            if not question or not number or not _prd_open(row, cols, raw_q, question):
                continue
            label = number if number.upper().startswith("Q") else "Q%s" % number
            gates.append({"group": group, "id": "%s %s" % (prefix, label), "text": question,
                          "needed_by": clean_cell(cell(row, cols["needed"])),
                          "owner": clean_cell(cell(row, cols["owner"])), "blocks": "",
                          "source": {"doc": rel, "heading": heading}})
    return gates


def date_domain(lanes, milestones):
    """First and last day of the months the lanes and milestones span."""
    starts = [p["start"] for lane in lanes for p in lane["phases"]]
    ends = [p["end"] for lane in lanes for p in lane["phases"] if p["end"]]
    for milestone in milestones:
        if milestone["due"]:
            due = date.fromisoformat(milestone["due"])
            starts.append(md.first_day(due.year, due.month))
            ends.append(due)
    if not starts:
        return None, None
    start, end = min(starts), max(ends or starts)
    return md.first_day(start.year, start.month), md.last_day(end.year, end.month)
