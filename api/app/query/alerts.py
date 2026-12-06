"""Spike alerts (contracts/metrics.md, "Spike alerts"): error groups and frustration per hour, ad lost money per day.
Rate = affected / base in a window; baseline = mean rate of the same window on the 7 previous days (no base = 0).
Alert iff affected >= 10 and rate > 3 x baseline; one per (kind, key, window), none while the same (kind, key) has one
from the last 6 hours."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from ..db import conn, fetchall, fetchone
from .core import Filters
from .errors import id_sql, key_sql
from .frustration import FRUSTRATED_MIN

UTC = timezone.utc
MIN_AFFECTED = 10
FACTOR = 3.0
DAYS = 7
QUIET = timedelta(hours=6)
KINDS = ("error_spike", "frustration_spike", "ad_loss_spike", "quality_drift", "pixel")
_COUNTABLE = "NOT s.is_bot AND NOT s.is_test"


def spike(affected: int, rate: float, baseline: float) -> bool:
    return affected >= MIN_AFFECTED and rate > FACTOR * baseline


def _baseline(rates: dict[int, float]) -> float:
    return sum(rates.get(k, 0.0) for k in range(1, DAYS + 1)) / DAYS


def _windows(start: datetime, end: datetime) -> str:
    """VALUES list of (k, a, b): the window shifted k days back, k = 0..7."""
    return ", ".join(f"({k}, '{(start - timedelta(days=k)).isoformat()}'::timestamptz, "
                     f"'{(end - timedelta(days=k)).isoformat()}'::timestamptz)" for k in range(DAYS + 1))


def check_errors(site: str, now: datetime) -> list[dict]:
    a, b = now - timedelta(hours=1), now
    w = _windows(a, b)
    base = {r["k"]: r["n"] for r in fetchall(
        f"SELECT w.k, count(DISTINCT e.session_id) AS n FROM (VALUES {w}) AS w(k,a,b) JOIN events e ON e.site_id=%(s)s "
        f"AND e.ts >= w.a AND e.ts < w.b JOIN sessions s ON s.id=e.session_id WHERE {_COUNTABLE} GROUP BY w.k", {"s": site})}
    rows = fetchall(
        f"SELECT w.k, {id_sql()} AS gid, min({key_sql()}) AS gkey, count(DISTINCT e.session_id) AS n "
        f"FROM (VALUES {w}) AS w(k,a,b) JOIN events e ON e.site_id=%(s)s AND e.ts >= w.a AND e.ts < w.b "
        f"AND e.type IN ('js_error','api_error') JOIN sessions s ON s.id=e.session_id WHERE {_COUNTABLE} GROUP BY 1, 2",
        {"s": site})
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["gid"], {"key": r["gkey"], "aff": {}})
        g["aff"][r["k"]] = r["n"]
    out = []
    for gid, g in groups.items():
        aff = g["aff"].get(0, 0)
        if not aff:
            continue
        rates = {k: (g["aff"].get(k, 0) / base[k]) if base.get(k) else 0.0 for k in range(DAYS + 1)}
        bl = _baseline(rates)
        if spike(aff, rates[0], bl):
            parts = g["key"].split("|")
            label = ({"kind": "js", "message": parts[1], "file": parts[2] or None, "line": parts[3] or None}
                     if parts[0] == "js" else {"kind": "api", "method": parts[1], "path": parts[2], "status": parts[3]})
            out.append({"kind": "error_spike", "key": gid, "bucket": _hour(now),
                        "data": {"rate": round(rates[0], 4), "baseline": round(bl, 4), "affected": aff, "base": base.get(0, 0),
                                 **label}})
    return out


def check_frustration(site: str, now: datetime) -> list[dict]:
    a, b = now - timedelta(minutes=90), now - timedelta(minutes=30)
    rows = {r["k"]: r for r in fetchall(
        f"SELECT w.k, count(s.frustration_score) AS scored, count(*) FILTER (WHERE s.frustration_score >= {FRUSTRATED_MIN}) "
        f"AS fr FROM (VALUES {_windows(a, b)}) AS w(k,a,b) JOIN sessions s ON s.site_id=%(s)s AND s.ended_at >= w.a "
        f"AND s.ended_at < w.b WHERE {_COUNTABLE} GROUP BY w.k", {"s": site})}
    rates = {k: (r["fr"] / r["scored"]) if r["scored"] else 0.0 for k, r in rows.items()}
    cur = rows.get(0)
    if not cur:
        return []
    bl = _baseline(rates)
    if not spike(cur["fr"], rates[0], bl):
        return []
    return [{"kind": "frustration_spike", "key": "", "bucket": _hour(now),
             "data": {"rate": round(rates[0], 4), "baseline": round(bl, 4), "affected": cur["fr"], "base": cur["scored"]}}]


def check_ad_loss(site: str, now: datetime) -> list[dict]:
    """Yesterday (site timezone) vs the mean of the 7 days before, per ad with loss_status ok."""
    from .meta import meta_campaigns
    tz = fetchone("SELECT timezone FROM sites WHERE id=%s", (site,))
    zone = ZoneInfo((tz or {}).get("timezone") or "UTC")
    yday = (now.astimezone(zone) - timedelta(days=1)).date()
    per_day: dict[date, dict] = {}
    for k in range(DAYS + 1):
        d = yday - timedelta(days=k)
        tree = meta_campaigns(Filters(site=site, date_from=d, date_to=d, now=now))
        per_day[d] = {"currency": tree.get("currency"),
                      "ads": {a["id"]: a for c in tree.get("campaigns", []) for s_ in c["adsets"] for a in s_["ads"]}}
    out = []
    for ad_id, ad in per_day[yday]["ads"].items():
        if ad.get("loss_status") != "ok" or not ad.get("lost_money"):
            continue
        prev = [per_day[yday - timedelta(days=k)]["ads"].get(ad_id) for k in range(1, DAYS + 1)]
        ok = [float(p["lost_money"] or 0) for p in prev if p and p.get("loss_status") == "ok"]
        bl = sum(ok) / len(ok) if ok else 0.0
        affected = int(ad["sessions"] - ad["goal_sessions"])
        lost = float(ad["lost_money"])
        if spike(affected, lost, bl):
            out.append({"kind": "ad_loss_spike", "key": ad_id, "bucket": yday.isoformat(),
                        "data": {"ad_name": ad.get("name"), "lost_money": round(lost, 2), "baseline_lost": round(bl, 2),
                                 "affected": affected, "currency": per_day[yday]["currency"], "date": yday.isoformat()}})
    return out


def _hour(now: datetime) -> str:
    return now.astimezone(UTC).replace(minute=0, second=0, microsecond=0).isoformat()


def store(site: str, found: list[dict], now: datetime) -> int:
    n = 0
    with conn() as c:
        for a in found:
            recent = c.execute("SELECT 1 FROM alerts WHERE site_id=%s AND kind=%s AND key=%s AND created_at > %s",
                               (site, a["kind"], a["key"], now - QUIET)).fetchone()
            if recent:
                continue
            r = c.execute("INSERT INTO alerts (site_id, kind, key, bucket, data, created_at) VALUES (%s,%s,%s,%s,%s,%s) "
                          "ON CONFLICT (site_id, kind, key, bucket) DO NOTHING RETURNING id",
                          (site, a["kind"], a["key"], a["bucket"], Jsonb(a["data"]), now)).fetchone()
            n += bool(r)
    return n


def check_site(site: str, now: datetime | None = None, daily: bool = True) -> int:
    now = now or datetime.now(UTC)
    found = check_errors(site, now) + check_frustration(site, now)
    if daily:
        from .pixel import check_alerts as pixel_alerts
        found += check_ad_loss(site, now) + pixel_alerts(site, now)
    return store(site, found, now)


def list_alerts(site: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    rows = fetchall("SELECT id, kind, key, data, created_at, read_at FROM alerts WHERE site_id=%s AND created_at > %s "
                    "ORDER BY created_at DESC, id DESC LIMIT 50", (site, now - timedelta(days=30)))
    return {"unread": sum(1 for r in rows if r["read_at"] is None),
            "alerts": [{**r, "created_at": r["created_at"].isoformat(),
                        "read_at": r["read_at"].isoformat() if r["read_at"] else None} for r in rows]}


def mark_read(site: str, ids: list[int] | None = None) -> int:
    with conn() as c:
        if ids is None:
            cur = c.execute("UPDATE alerts SET read_at=now() WHERE site_id=%s AND read_at IS NULL", (site,))
        else:
            cur = c.execute("UPDATE alerts SET read_at=now() WHERE site_id=%s AND read_at IS NULL AND id = ANY(%s)",
                            (site, [int(i) for i in ids]))
        return cur.rowcount
