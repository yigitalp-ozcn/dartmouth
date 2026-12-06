"""Error groups (contracts/metrics.md, "Error groups"): js_error and api_error events grouped by message + file + line
(JS) or method + path + status (API). The key is one SQL expression, shared by the groups, the sessions filter and the
impact card condition."""
from ..db import fetchall
from .core import LOW_DATA_MIN, Filters, low, where

ERROR_TYPES = ("js_error", "api_error")
# path segments that are ids: digits, UUIDs, 16+ hex characters
_ID_SEG = r"/([0-9]+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}|[0-9a-fA-F]{16,})(?=/|$)"


def key_sql(a: str = "e") -> str:
    """The group key of an error event `a` (text)."""
    return (f"(CASE WHEN {a}.type='js_error' THEN 'js|' || left(coalesce({a}.props->>'message',''),200) || '|' || "
            f"split_part(split_part(coalesce({a}.props->>'file',''),'?',1),'#',1) || '|' || coalesce({a}.props->>'line','') "
            f"ELSE 'api|' || upper(coalesce({a}.props->>'method','')) || '|' || "
            f"regexp_replace(coalesce({a}.props->>'path',''), '{_ID_SEG}', '/:id', 'g') || '|' || "
            f"coalesce({a}.props->>'status','') END)")


def id_sql(a: str = "e") -> str:
    """Group id: first 12 hex of md5(key)."""
    return f"left(md5({key_sql(a)}),12)"


def group_cond_sql(params: dict, group_id: str, pname: str = "eg", s: str = "s") -> str:
    """SQL boolean: session `s` had an event of the error group."""
    params[pname] = group_id
    return (f"EXISTS (SELECT 1 FROM events eg WHERE eg.session_id={s}.id AND eg.type IN ('js_error','api_error') "
            f"AND {id_sql('eg')}=%({pname})s)")


def ad_names_map(site: str) -> dict[str, str]:
    return {r["id"]: r["name"] for r in fetchall("SELECT id, name FROM meta_ads WHERE site_id=%s", (site,))}


def valid_id(group_id) -> bool:
    return isinstance(group_id, str) and len(group_id) == 12 and all(c in "0123456789abcdef" for c in group_id)


def errors(f: Filters, limit: int = 50) -> dict:
    f = f.resolved()
    p: dict = {"lim": max(1, min(int(limit), 200))}
    w = where(f, p)
    total = fetchall(f"SELECT count(*) AS n FROM sessions s WHERE {w}", p)[0]["n"]
    rows = fetchall(
        f"WITH ev AS (SELECT {id_sql()} AS gid, {key_sql()} AS gkey, e.type, e.ts, e.session_id, e.props, "
        f"s.ad_id, s.device, s.browser FROM events e JOIN sessions s ON s.id=e.session_id "
        f"WHERE e.type IN ('js_error','api_error') AND {w}), "
        f"g AS (SELECT gid, min(gkey) AS gkey, min(type) AS type, count(*) AS events, count(DISTINCT session_id) AS sessions, "
        f"min(ts) AS first_seen, max(ts) AS last_seen, "
        f"(array_agg(props->>'message' ORDER BY ts DESC))[1] AS message, (array_agg(props->>'file' ORDER BY ts DESC))[1] AS file, "
        f"(array_agg(props->>'line' ORDER BY ts DESC))[1] AS line, (array_agg(props->>'method' ORDER BY ts DESC))[1] AS method, "
        f"(array_agg(props->>'status' ORDER BY ts DESC))[1] AS status FROM ev GROUP BY gid "
        f"ORDER BY sessions DESC, events DESC, gid LIMIT %(lim)s), "
        f"per_s AS (SELECT DISTINCT ON (gid, session_id) gid, session_id, ad_id, device, browser, ts FROM ev "
        f"WHERE gid IN (SELECT gid FROM g) ORDER BY gid, session_id, ts DESC) "
        f"SELECT g.*, (SELECT jsonb_object_agg(k, n) FROM (SELECT coalesce(ad_id,'') AS k, count(*) AS n FROM per_s "
        f"  WHERE per_s.gid=g.gid GROUP BY 1) x) AS ads, "
        f"(SELECT jsonb_object_agg(k, n) FROM (SELECT coalesce(device,'') AS k, count(*) AS n FROM per_s "
        f"  WHERE per_s.gid=g.gid GROUP BY 1) x) AS devices, "
        f"(SELECT jsonb_object_agg(k, n) FROM (SELECT coalesce(browser,'') AS k, count(*) AS n FROM per_s "
        f"  WHERE per_s.gid=g.gid GROUP BY 1) x) AS browsers, "
        f"(SELECT array_agg(session_id) FROM (SELECT session_id FROM per_s WHERE per_s.gid=g.gid ORDER BY ts DESC, session_id "
        f"  LIMIT 5) x) AS samples FROM g ORDER BY g.sessions DESC, g.events DESC, g.gid", p)
    names = ad_names_map(f.site)
    error_sessions = fetchall(
        f"SELECT count(*) AS n FROM sessions s WHERE {w} AND EXISTS (SELECT 1 FROM events e WHERE e.session_id=s.id "
        f"AND e.type IN ('js_error','api_error'))", p)[0]["n"]
    groups = []
    for r in rows:
        js = r["type"] == "js_error"
        parts = r["gkey"].split("|")
        ads = sorted(((k, n) for k, n in (r["ads"] or {}).items() if k), key=lambda x: (-x[1], x[0]))[:5]
        groups.append({
            "id": r["gid"], "kind": "js" if js else "api",
            "message": (r["message"] or "") if js else None,
            "file": (parts[2] or None) if js else None,
            "line": (int(parts[3]) if parts[3].isdigit() else None) if js else None,
            "method": None if js else (parts[1] or None),
            "path": None if js else parts[2],
            "status": None if js else (int(parts[3]) if parts[3].isdigit() else None),
            "events": r["events"], "sessions": r["sessions"],
            "share": round(r["sessions"] / total, 4) if total else None,
            "first_seen": r["first_seen"].isoformat(), "last_seen": r["last_seen"].isoformat(),
            "ads": [{"ad_id": k, "name": names.get(k), "sessions": n} for k, n in ads],
            "devices": {k: n for k, n in sorted((r["devices"] or {}).items(), key=lambda x: -x[1]) if k},
            "browsers": {k: n for k, n in sorted((r["browsers"] or {}).items(), key=lambda x: -x[1]) if k},
            "sample_sessions": list(r["samples"] or []),
            "condition": {"error_group": r["gid"]},
        })
    return {"total_sessions": total, "error_sessions": error_sessions, "low_data": low(total), "groups": groups}


__all__ = ["errors", "group_cond_sql", "id_sql", "key_sql", "valid_id", "ERROR_TYPES", "LOW_DATA_MIN"]
