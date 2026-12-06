"""Live visitors (metrics.md, "Live visitors"): countable sessions whose last event is at most 5 minutes old."""
from datetime import datetime, timedelta

from ..db import fetchall
from .core import UTC, countable, iso
from . import quality

LIVE_WINDOW = timedelta(minutes=5)


def live(site: str, now: datetime | None = None, limit: int = 50) -> dict:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    # live sessions 60 s old and not scored yet get their quality now (metrics.md, "Visitor quality score")
    quality.score_sessions("s.quality_at IS NULL AND s.ended_at >= %(t)s", {"t": now - LIVE_WINDOW}, now=now, site=site)
    rows = fetchall(
        f"WITH l AS (SELECT s.* FROM sessions s WHERE s.site_id=%(s)s AND s.ended_at >= %(t)s AND {countable('s')}) "
        "SELECT (SELECT count(*) FROM l) AS n, (SELECT count(*) FROM l WHERE NULLIF(l.ad_id,'') IS NOT NULL) AS n_meta, "
        "p.id, p.device, p.source, p.ad_id, ma.name AS ad_name, p.event_count, p.ended_at, p.quality_score, p.quality_model_version, "
        "EXTRACT(EPOCH FROM (p.ended_at - p.started_at)) AS duration_s, "
        "(SELECT e.path FROM events e WHERE e.session_id=p.id AND e.type='page_view' ORDER BY e.ts DESC, e.id DESC LIMIT 1) AS page "
        "FROM (SELECT 1) one LEFT JOIN LATERAL (SELECT * FROM l ORDER BY l.ended_at DESC, l.id LIMIT %(lim)s) p ON true "
        "LEFT JOIN meta_ads ma ON ma.site_id=p.site_id AND ma.id=p.ad_id "
        "ORDER BY p.ended_at DESC NULLS LAST, p.id",
        {"s": site, "t": now - LIVE_WINDOW, "lim": max(1, min(int(limit), 200))})
    return {
        "count": int(rows[0]["n"]), "from_meta": int(rows[0]["n_meta"]), "as_of": iso(now),
        "rows": [{"session_id": r["id"], "device": r["device"], "source": r["source"], "ad_id": r["ad_id"],
                  "ad_name": (r["ad_name"] or r["ad_id"]) if r["ad_id"] else None, "page": r["page"],
                  "duration_s": int(r["duration_s"] or 0), "event_count": int(r["event_count"] or 0),
                  "last_event_at": iso(r["ended_at"]),
                  "quality_score": r["quality_score"], "qualified": quality.qualified(r["quality_score"], r["quality_model_version"])} for r in rows if r["id"] is not None],
    }
