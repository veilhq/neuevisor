"""Pure rollup of work items onto roadmap lanes and milestones; no network."""

DONE_STATES = {"Closed", "Done", "Resolved"}
REMOVED_STATE = "Removed"


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _percent(done, total):
    return round(done / total * 100) if total else None


def _drifts(story, dates, last_planned_end):
    """True when the item's iteration falls outside the story's planned sprint."""
    if not story or not dates:
        return False
    start, end = dates
    plan_start, plan_end = story.get("sprint_start"), story.get("sprint_end")
    if plan_start and plan_end:
        return end < plan_start or start > plan_end
    if not story.get("sprint") and last_planned_end:
        return start <= last_planned_end
    return False


def _lane_item(item, story, iteration_dates, last_end):
    state = item.get("state") or ""
    done = state in DONE_STATES
    iteration = item.get("iteration") or ""
    return {
        "id": _int(item.get("id")), "title": item.get("title") or "", "type": item.get("type") or "",
        "state": state, "done": done, "points": item.get("points"), "iteration": iteration,
        "parent": _int(item.get("parent")), "url": item.get("url") or "", "in_ado": True,
        "planned": (story.get("sprint") or "Later") if story else "",
        "drift": not done and _drifts(story, iteration_dates.get(iteration), last_end),
    }


def _plan_only_item(story):
    return {"id": story.get("id") or "", "title": story.get("title") or "", "type": "User Story",
            "state": "", "done": False, "points": story.get("points"), "iteration": story.get("sprint") or "",
            "parent": None, "url": "", "in_ado": False}


def _lane_totals(items):
    counted = [i for i in items if i["state"] != REMOVED_STATE]
    done = sum(1 for i in counted if i["done"])
    return counted, {
        "done_items": done, "total_items": len(counted),
        "done_points": sum(i["points"] or 0 for i in counted if i["done"]),
        "total_points": sum(i["points"] or 0 for i in counted),
        "percent": _percent(done, len(counted)),
    }


def _count(states):
    states = [s for s in states if s != REMOVED_STATE]
    return sum(1 for s in states if s in DONE_STATES), len(states)


def _milestone_progress(milestone, plan_stories, by_id):
    listed = milestone.get("stories") or []
    states = []
    if listed:
        states = [(by_id.get(_int(sid)) or {}).get("state") or "" for sid in listed]
    elif milestone.get("due"):
        for story in plan_stories:
            end = story.get("sprint_end")
            if story.get("lane") == milestone.get("lane") and end and end <= milestone["due"]:
                states.append((by_id.get(_int(story.get("ado_id"))) or {}).get("state") or "")
    done, total = _count(states)
    return {"planned_done": done, "planned_total": total, "percent": _percent(done, total)}


def rollup(roadmap, items, iteration_dates=None):
    """{"lanes", "milestones", "items"} keyed by lane id and milestone id."""
    lanes = roadmap.get("lanes") or []
    plan_stories = roadmap.get("plan_stories") or []
    iteration_dates = iteration_dates or {}
    lane_ids = [lane["id"] for lane in lanes if lane.get("id")]
    plan_by_ado = {_int(s.get("ado_id")): s for s in plan_stories if _int(s.get("ado_id")) is not None}
    last_end = max((s["sprint_end"] for s in plan_stories if s.get("sprint_end")), default=None)
    feature_lane = {_int(f): lane["id"] for lane in lanes for f in lane.get("features") or [] if _int(f) is not None}
    by_id, lane_items = {}, {lid: [] for lid in lane_ids}
    for item in items or []:
        item_id = _int(item.get("id"))
        if item_id is None or item_id in by_id:
            continue
        by_id[item_id] = item
        story = plan_by_ado.get(item_id)
        lane_id = feature_lane.get(_int(item.get("parent"))) or (story or {}).get("lane")
        if lane_id in lane_items:
            lane_items[lane_id].append(_lane_item(item, story, iteration_dates, last_end))
    for story in plan_stories:
        ado_id = _int(story.get("ado_id"))
        if story.get("lane") in lane_items and not (ado_id is not None and ado_id in by_id):
            lane_items[story["lane"]].append(_plan_only_item(story))
    lane_out = {}
    for lane_id in lane_ids:
        lane_items[lane_id], lane_out[lane_id] = _lane_totals(lane_items[lane_id])
    milestone_out = {m.get("id"): _milestone_progress(m, plan_stories, by_id) for m in roadmap.get("milestones") or []}
    return {"lanes": lane_out, "milestones": milestone_out, "items": lane_items}
