"""Build the roadmap payload from the configured source documents."""

from datetime import date, datetime

from core.log import get_logger
from views import settings

from . import markdown as md
from . import parse

logger = get_logger("neuevisor")


def _read(rel, errors):
    path = settings.workspace_file(rel)
    if path is None:
        errors.append("Source doc path is outside the workspace: %s" % rel)
        return None
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        errors.append("Missing source doc: %s" % rel)
    except (OSError, UnicodeDecodeError) as exc:
        errors.append("Could not read %s: %s" % (rel, exc))
    return None


def _guard(label, errors, fn, default):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - one bad doc must not break the view
        errors.append("Could not parse %s: %s" % (label, exc))
        return default


def _roadmap_parts(text, cfg, plan_milestones, errors):
    tables = md.read_tables(text)
    keywords = cfg["lane_keywords"]
    lanes = parse.parse_phases(tables, cfg["roadmap_doc"], keywords, errors)
    milestones = parse.parse_milestones(tables, lanes, plan_milestones, cfg["roadmap_doc"], keywords, errors)
    return lanes, milestones, parse.parse_roadmap_gates(tables, cfg["roadmap_doc"])


def _close_phases(lanes, domain_end):
    for lane in lanes:
        for phase in lane["phases"]:
            end = phase["end"] or domain_end or phase["start"]
            phase["start"], phase["end"] = phase["start"].isoformat(), end.isoformat()
            del phase["open"]


def build(today=None) -> dict:
    """The roadmap payload; never raises. Source problems are listed in "errors"."""
    cfg = settings.roadmap()
    if cfg is None:
        return {"ok": False, "reason": "not_configured"}
    today = today or date.today()
    errors, lanes, milestones, gates, plan_stories, sprints, plan_ms = [], [], [], [], [], [], {}
    roadmap_text = _read(cfg["roadmap_doc"], errors)
    plan_text = _read(cfg["story_plan_doc"], errors) if cfg["story_plan_doc"] else None
    if plan_text is not None:
        plan_tables = md.read_tables(plan_text)
        plan_ms = _guard(cfg["story_plan_doc"], errors, lambda: parse.parse_plan_milestones(plan_tables), {})
        sprints = _guard(cfg["story_plan_doc"], errors, lambda: parse.parse_sprints(plan_text), [])
    if roadmap_text is not None:
        lanes, milestones, gates = _guard(cfg["roadmap_doc"], errors,
                                          lambda: _roadmap_parts(roadmap_text, cfg, plan_ms, errors), ([], [], []))
    if plan_text is not None:
        plan_stories = _guard(cfg["story_plan_doc"], errors, lambda: parse.parse_plan_stories(
            plan_tables, sprints, lanes, cfg["lane_keywords"], errors), [])
    for source in cfg["prd_sources"]:
        text = _read(source["path"], errors)
        if text is not None:
            gates.extend(_guard(source["path"], errors,
                                lambda: parse.parse_prd_gates(text, source["path"], source["prefix"]), []))
    d_start, d_end = parse.date_domain(lanes, milestones)
    _close_phases(lanes, d_end)
    for message in errors:
        logger.warning("roadmap data: %s", message)
    return {
        "ok": True, "generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "today": today.isoformat(),
        "domain": {"start": d_start.isoformat() if d_start else None, "end": d_end.isoformat() if d_end else None},
        "phase_kinds": list(parse.PHASE_KINDS), "lanes": lanes, "milestones": milestones,
        "plan_stories": plan_stories, "sprints": sprints, "gates": gates, "errors": errors,
    }
