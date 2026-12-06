"""Analytics endpoints: thin wrappers over app.query."""
import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from .. import query as q

router = APIRouter()


def check_range(date_from: date | None, date_to: date | None) -> None:
    """Shared by every endpoint that takes from/to (api.md: longer than 400 days is 422)."""
    if q.range_too_long(date_from, date_to):
        raise HTTPException(422, f"date range longer than {q.MAX_RANGE_DAYS} days")


def filters(site: str, date_from: date | None = Query(None, alias="from"), date_to: date | None = Query(None, alias="to"),
            ad_id: str | None = None, device: str | None = None, goal: int | None = None,
            source: str | None = None, utm_campaign: str | None = None, browser: str | None = None,
            missing: str | None = None, attribution: str = "last") -> q.Filters:
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    check_range(date_from, date_to)
    fields = tuple(missing.split(",")) if missing else ()
    if set(fields) - {"ad_id", "utm_campaign", "source", "browser"}:
        raise HTTPException(400, "unknown missing dimension")
    if attribution not in ("last", "first"):
        raise HTTPException(400, "attribution must be last|first")
    return q.Filters(site=site, date_from=date_from, date_to=date_to, ad_id=ad_id, device=device, goal_id=goal,
                     source=source, utm_campaign=utm_campaign, browser=browser, missing=fields, attribution=attribution)


def run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except q.BadQuery as e:
        raise HTTPException(422, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/api/overview")
def overview(f: q.Filters = Depends(filters)):
    return run(q.overview, f)


@router.get("/api/campaigns")
def campaigns(group_by: str = "utm_campaign", f: q.Filters = Depends(filters)):
    return run(q.campaigns, f, group_by)


@router.get("/api/funnel")
def funnel(breakdown: str | None = None, f: q.Filters = Depends(filters)):
    return run(q.funnel, f, breakdown)


@router.get("/api/sessions")
def sessions(goal_reached: bool | None = None, reached: str | None = None, not_reached: str | None = None,
             has_rage_click: bool | None = None, has_error: bool | None = None, recording: str | None = None,
             limit: int = 50, offset: int = 0, journey: str | None = None, level: str = "source", path: str | None = None,
             frustrated: bool | None = None, signal: str | None = None, error_group: str | None = None,
             quality: str | None = None, f: q.Filters = Depends(filters)):
    def go():
        sids = vids = None
        if path:
            try:
                spec = json.loads(path)
            except ValueError:
                raise q.BadQuery("path must be JSON")
            if not isinstance(spec, dict):
                raise q.BadQuery("path must be a JSON object")
            sids = q.path_sessions(f, spec)
        if journey:
            vids = q.journey_visitors(f, level, journey)
        return q.sessions(f, goal_reached, reached, not_reached, has_rage_click, has_error, recording, limit, offset,
                          session_ids=sids, visitor_ids=vids, frustrated=frustrated, signal=signal,
                          error_group=error_group, quality=quality)
    return run(go)


@router.get("/api/errors")
def errors(limit: int = 50, f: q.Filters = Depends(filters)):
    """Error groups (metrics.md, "Error groups")."""
    return run(q.errors, f, limit)


@router.get("/api/alerts")
def alerts_list(site: str):
    """Bell in the top bar (metrics.md, "Spike alerts"): the last 30 days, newest first."""
    from ..query import alerts as A
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return run(A.list_alerts, site)


class AlertsRead(BaseModel):
    ids: list[int] | None = None


@router.post("/api/alerts/read")
def alerts_read(site: str, body: AlertsRead | None = None):
    from ..query import alerts as A
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return {"updated": A.mark_read(site, body.ids if body else None)}


@router.get("/api/quality/model")
def quality_model(site: str):
    """Ayarlar > Kalite modeli (metrics.md, "Visitor quality score")."""
    from ..query import quality as Q
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return run(Q.model_info, site)


@router.post("/api/quality/retrain")
def quality_retrain(site: str):
    """"Şimdi yeniden eğit": trains now and promotes by the contract's rule."""
    from ..query import quality as Q
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return run(Q.train, site)


@router.get("/api/impact")
def impact(condition: str, f: q.Filters = Depends(filters)):
    """Impact card (metrics.md, "Impact card"); condition is JSON with exactly one key."""
    def go():
        try:
            cond = json.loads(condition)
        except ValueError:
            raise ValueError("condition must be JSON")
        return q.impact(f, cond)
    return run(go)


@router.get("/api/live")
def live(site: str):
    if not q.site_exists(site):
        raise HTTPException(404, f"site '{site}' not found")
    return q.live(site)


@router.get("/api/journeys/channels")
def journeys(level: str = "source", f: q.Filters = Depends(filters)):
    return run(q.channels, f, level)


@router.get("/api/paths")
def paths(start_kind: str = "session", start: str | None = None, direction: str = "forward", steps: int = 4,
          group: str = "exact", f: q.Filters = Depends(filters)):
    return run(q.paths, f, start_kind, start, direction, steps, group)


@router.get("/api/sessions/{session_id}")
def session(session_id: str, site: str):
    r = q.session_detail(session_id, site)  # another site's session is 404, like a missing one
    if r is None:
        raise HTTPException(404, "session not found")
    return r


@router.get("/api/sessions/{session_id}/recording")
def recording(session_id: str, site: str):
    r = q.recording(session_id, site)
    if r is None:
        raise HTTPException(404, "no recording")
    return r


@router.get("/api/compare")
def compare(rows: str = "ad", cols: str = "device", metric: str = "conversion", f: q.Filters = Depends(filters)):
    return run(q.compare, f, rows, cols, metric, f.attribution)


class QueryIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    site: str
    date_from: date | None = Field(None, alias="from")
    date_to: date | None = Field(None, alias="to")
    event: str | None = None
    measure: str = "count"
    breakdown: str | list[str] | None = None
    granularity: str = "total"
    filters: list[dict[str, Any]] = []
    # v2 (api.md, "Report query v2")
    version: int | None = None
    measures: list[str] | None = None
    prop: str | None = None
    compare: str = "none"
    top: int = 10
    goal: int | None = None


@router.post("/api/query")
def query(body: QueryIn):
    if not q.site_exists(body.site):
        raise HTTPException(404, "site not found")
    f = q.Filters(site=body.site, date_from=body.date_from, date_to=body.date_to, goal_id=body.goal)
    if body.measures is not None or body.version == 2:
        spec = body.model_dump(include={"event", "measures", "prop", "breakdown", "granularity", "filters", "compare", "top"})
        return run(q.run_report, f, spec)
    if isinstance(body.breakdown, list):
        raise HTTPException(422, "a list breakdown needs measures (v2)")
    return run(q.run_query, f, body.event, body.measure, body.breakdown, body.granularity, body.filters)


class ReportIn(BaseModel):
    site: str
    name: str
    spec: dict[str, Any]


@router.get("/api/saved_reports")
def saved_reports(site: str):
    return q.list_reports(site)


@router.post("/api/saved_reports")
def create_report(body: ReportIn):
    if not q.site_exists(body.site):
        raise HTTPException(404, "site not found")
    return q.create_report(body.site, body.name, body.spec)


@router.delete("/api/saved_reports/{rid}")
def delete_report(rid: int, site: str):
    if not q.delete_report(rid, site):
        raise HTTPException(404, "not found")
    return {"ok": True}


@router.get("/api/events")
def events(f: q.Filters = Depends(filters)):
    return q.events_catalogue(f)


class GoalIn(BaseModel):
    site: str | None = None
    name: str | None = None
    kind: str | None = None
    match: str | None = None
    is_primary: bool | None = None
    meta_action_type: str | None = None


def _mapping(body: GoalIn):
    """Omitted -> q.UNSET (create: default rule, patch: unchanged); null or "" -> no mapping."""
    return body.meta_action_type if "meta_action_type" in body.model_fields_set else q.UNSET


@router.get("/api/goals")
def goals(site: str):
    return q.list_goals(site)


@router.post("/api/goals")
def create_goal(body: GoalIn, site: str | None = None):
    s = body.site or site
    if not s or not q.site_exists(s):
        raise HTTPException(404, "site not found")
    return run(q.create_goal, s, body.name or "", body.kind or "", body.match or "", bool(body.is_primary),
               meta_action_type=_mapping(body))


@router.patch("/api/goals/{goal_id}")
def patch_goal(goal_id: int, body: GoalIn, site: str | None = None):
    s = site or body.site
    if not s:
        raise HTTPException(422, "site is required")
    r = run(q.update_goal, goal_id, s, name=body.name, kind=body.kind, match=body.match, is_primary=body.is_primary,
            meta_action_type=_mapping(body))
    if r is None:
        raise HTTPException(404, "goal not found")
    return r


@router.delete("/api/goals/{goal_id}")
def delete_goal(goal_id: int, site: str):
    if not q.delete_goal(goal_id, site):
        raise HTTPException(404, "goal not found")
    return {"ok": True}


@router.get("/api/summary")
def summary(f: q.Filters = Depends(filters)):
    """Genel bakış "Özet" (metrics.md, "Summary"): rules only; the agent's state only decides "Ajanla incele"."""
    from ..agent import model as M
    return run(q.summary, f, M.configured())
