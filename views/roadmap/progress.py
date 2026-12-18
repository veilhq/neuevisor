"""Live roadmap progress: the doc payload rolled up against Azure DevOps work items."""

from datetime import datetime

from core.log import get_logger
from views import settings

from . import ado, data
from .rollup import rollup

logger = get_logger("neuevisor")

BATCH = 200
CHILD_CAP = 1000
FIELDS = ["System.Id", "System.Title", "System.State", "System.WorkItemType", "System.IterationPath",
          "System.Parent", "Microsoft.VSTS.Scheduling.StoryPoints"]


def _iterations(client, project, team, today, errors):
    current, dates = None, {}
    try:
        for it in client.team_iterations(project, team):
            attrs = it.get("attributes") or {}
            start, end = (attrs.get("startDate") or "")[:10], (attrs.get("finishDate") or "")[:10]
            if not (start and end):
                continue
            dates[it.get("name", "")] = (start, end)
            if start <= today <= end:
                current = {"name": it.get("name", ""), "start": start, "end": end}
    except Exception as exc:  # noqa: BLE001 - dates are optional
        logger.warning("roadmap progress: team iteration fetch failed: %s", exc)
        errors.append("Iteration dates unavailable.")
    return current, dates


def _wanted_ids(client, project, roadmap, errors):
    features = sorted({int(f) for lane in roadmap["lanes"] for f in lane.get("features") or []})
    ids = set()
    if features:
        wiql = ("SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project "
                "AND [System.Parent] IN (%s) AND [System.WorkItemType] IN ('User Story', 'Bug')"
                % ", ".join(str(f) for f in features))
        found = client.query_ids(project, wiql, CHILD_CAP)
        if len(found) >= CHILD_CAP:
            errors.append("Feature child query returned %d items; results may be truncated." % len(found))
        ids.update(int(i) for i in found)
    ids.update(int(s["ado_id"]) for s in roadmap["plan_stories"] if s.get("ado_id") is not None)
    for milestone in roadmap["milestones"]:
        ids.update(int(s) for s in milestone.get("stories") or [])
    return sorted(ids)


def _shape(raw, edit_base):
    out = []
    for wi in raw:
        fields = wi.get("fields") or {}
        out.append({
            "id": wi.get("id"), "title": fields.get("System.Title", ""), "type": fields.get("System.WorkItemType", ""),
            "state": fields.get("System.State", ""), "points": fields.get("Microsoft.VSTS.Scheduling.StoryPoints"),
            "iteration": (fields.get("System.IterationPath") or "").split("\\")[-1],
            "parent": fields.get("System.Parent"), "url": "%s%s" % (edit_base, wi.get("id")),
        })
    return out


def _progress(roadmap, ado_cfg, client):
    errors = []
    project = ado_cfg["project"]
    today = roadmap["today"]
    current, dates = _iterations(client, project, ado_cfg["team"], today, errors)
    ids = _wanted_ids(client, project, roadmap, errors)
    raw = []
    for i in range(0, len(ids), BATCH):
        raw.extend(client.work_items(project, ids[i:i + BATCH], FIELDS))
    edit_base = "https://dev.azure.com/%s/%s/_workitems/edit/" % (ado_cfg["org"], project)
    items = _shape(raw, edit_base)
    result = rollup(roadmap, items, dates)
    return {"ok": True, "fetched": datetime.now().strftime("%Y-%m-%d %H:%M"), "iteration": current,
            "lanes": result["lanes"], "milestones": result["milestones"], "items": result["items"],
            "errors": errors}


def refresh(session=None, header_source=None) -> dict:
    """Progress payload, or {"ok": False, "reason", "error"}; never raises."""
    cfg = settings.roadmap()
    if cfg is None:
        return {"ok": False, "reason": "not_configured", "error": "Roadmap is not configured."}
    ado_cfg = cfg["ado"]
    if not all(ado_cfg.values()):
        return {"ok": False, "reason": "no_ado_config", "error": "ADO org, project and team are not configured."}
    roadmap = data.build()
    if not roadmap.get("ok"):
        return roadmap
    try:
        client = ado.Client(ado_cfg["org"], session=session, header_source=header_source or ado.auth_header)
        return _progress(roadmap, ado_cfg, client)
    except ado.AdoError as exc:
        return {"ok": False, "reason": "auth", "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - the doc roadmap still renders without progress
        logger.warning("roadmap progress failed: %s", exc)
        return {"ok": False, "reason": "ado_error", "error": "Azure DevOps could not be reached or refused the request."}
