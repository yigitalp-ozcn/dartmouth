"""Shared pieces: Filters, goal / funnel-step SQL helpers, formatting. No endpoint logic here."""
import time
from dataclasses import dataclass, replace
from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..db import fetchall, fetchone

UTC = timezone.utc
DEVICE_LABELS = {"mobile": "Mobil", "desktop": "Masaüstü", "tablet": "Tablet"}
DEFAULT_TZ = "Europe/Istanbul"
LOW_DATA_MIN = 30  # metrics.md, "Countable sessions": the one low-data threshold for every screen


def low(n) -> bool:
    """A population with fewer than LOW_DATA_MIN sessions is low data (metrics.md)."""
    return (n or 0) < LOW_DATA_MIN


MAX_RANGE_DAYS = 400  # api.md: a longer range is 422


def range_too_long(date_from: date | None, date_to: date | None) -> bool:
    """True when the inclusive range would exceed MAX_RANGE_DAYS (a missing `to` means today, UTC is close enough
    for a 400-day bound)."""
    if date_from is None:
        return False
    to = date_to or datetime.now(timezone.utc).date()
    return (to - date_from).days + 1 > MAX_RANGE_DAYS


class BadQuery(ValueError):
    """Malformed free-form query spec (HTTP 422)."""


def _zone(tz: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz or DEFAULT_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_TZ)


def today(tz: str | None = None, now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(_zone(tz)).date()


_TZ_CACHE: dict[str, tuple[float, str]] = {}
_TZ_TTL = 30.0


def site_tz(site: str) -> str:
    """The site's IANA timezone (days are cut in it). Cached briefly; `forget_site_tz` after a change."""
    hit = _TZ_CACHE.get(site)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    r = fetchone("SELECT timezone FROM sites WHERE id=%(s)s", {"s": site})
    tz = (r or {}).get("timezone") or DEFAULT_TZ
    _TZ_CACHE[site] = (time.monotonic() + _TZ_TTL, tz)
    return tz


def forget_site_tz(site: str) -> None:
    _TZ_CACHE.pop(site, None)


def countable(a: str = "s") -> str:
    """Sessions that count in every metric: a page view, not a bot, not test traffic (metrics.md)."""
    return f"{a}.page_count > 0 AND NOT {a}.is_bot AND NOT {a}.is_test"


@dataclass
class Filters:
    site: str
    date_from: date | None = None
    date_to: date | None = None
    ad_id: str | None = None
    device: str | None = None
    goal_id: int | None = None
    source: str | None = None
    utm_campaign: str | None = None
    browser: str | None = None
    missing: tuple[str, ...] = ()
    exclude_ad_id: str | None = None   # agent cohort tests: only ad sessions of OTHER ads
    exclude_browser: str | None = None
    attribution: str = "last"          # "first": the ad_id filter matches the visitor's first ad (metrics.md)
    tz: str | None = None              # site timezone; filled by resolved()
    cut: dtime | None = None           # last day ends at this local time (fair previous period, metrics.md)
    now: datetime | None = None        # the clock (tests inject it); None = server time

    def resolved(self) -> "Filters":
        tz = self.tz or site_tz(self.site)
        to = self.date_to or today(tz, self.now)
        frm = self.date_from or (to - timedelta(days=13))
        if frm > to:
            raise ValueError("from > to")
        if (to - frm).days + 1 > MAX_RANGE_DAYS:
            raise BadQuery(f"date range longer than {MAX_RANGE_DAYS} days")
        return replace(self, date_from=frm, date_to=to, tz=tz)

    @property
    def days(self) -> int:
        r = self.resolved()
        return (r.date_to - r.date_from).days + 1

    @property
    def as_of(self) -> datetime:
        return (self.now or datetime.now(UTC)).astimezone(UTC)

    @property
    def partial_today(self) -> bool:
        """The period's last day is today in the site's timezone: that day is unfinished (metrics.md)."""
        r = self.resolved()
        return r.cut is None and r.date_to == today(r.tz, r.as_of)

    def prev(self) -> "Filters":
        """Equal-length period just before; while today is unfinished its last day is cut at the current local
        time of day (metrics.md, "Today and the previous period")."""
        r = self.resolved()
        d = r.days
        pt = r.date_from - timedelta(days=1)
        cut = r.as_of.astimezone(_zone(r.tz)).time().replace(tzinfo=None) if r.partial_today else None
        return replace(r, date_from=pt - timedelta(days=d - 1), date_to=pt, cut=cut, now=r.as_of)

    def with_(self, **kw) -> "Filters":
        return replace(self, **kw)


def _ts(d: date, tz: str | None = None) -> datetime:
    """Local midnight of day `d` in `tz` (default UTC), as an aware datetime."""
    return datetime(d.year, d.month, d.day, tzinfo=_zone(tz) if tz else UTC)


def period_bounds(f: Filters) -> tuple[datetime, datetime]:
    f = f.resolved()
    if f.cut is not None:  # wall-clock arithmetic on the local midnight: 14:30 local on the last day
        last = _ts(f.date_to, f.tz)
        end = last + timedelta(hours=f.cut.hour, minutes=f.cut.minute, seconds=f.cut.second,
                               microseconds=f.cut.microsecond)
        return _ts(f.date_from, f.tz), end.astimezone(UTC)
    return _ts(f.date_from, f.tz), _ts(f.date_to + timedelta(days=1), f.tz)


def period_days(f: Filters) -> list[date]:
    f = f.resolved()
    return [f.date_from + timedelta(days=i) for i in range(f.days)]


def day_bucket(col: str, f: Filters, params: dict, pname: str = "dayb") -> str:
    """SQL int expression: 1-based index of the site-local day of timestamp `col` within the period
    (index i ↔ period_days(f)[i-1]). Bounds are computed here, so the database needs no timezone data."""
    f = f.resolved()
    days = period_days(f)
    params[pname] = [_ts(d, f.tz) for d in days]
    return f"width_bucket({col}, %({pname})s::timestamptz[])"


def where(f: Filters, params: dict, a: str = "s", pfx: str = "", skip: tuple = ()) -> str:
    """WHERE fragment for sessions alias `a` (countable sessions only). `skip` may contain 'ad_id', 'device'."""
    f = f.resolved()
    t0, t1 = period_bounds(f)
    params.update({pfx + "site": f.site, pfx + "t0": t0, pfx + "t1": t1})
    p = [f"{a}.site_id=%({pfx}site)s", f"{a}.started_at >= %({pfx}t0)s", f"{a}.started_at < %({pfx}t1)s",
         countable(a)]
    for field in ("ad_id", "utm_campaign", "source", "device", "browser"):
        if field in skip:
            continue
        value = getattr(f, field)
        if value is not None:
            params[pfx + field] = value
            if field == "ad_id" and f.attribution == "first":
                p.append(f"EXISTS (SELECT 1 FROM visitors fv WHERE fv.id={a}.visitor_id AND fv.site_id={a}.site_id "
                         f"AND fv.first_ad_id=%({pfx}ad_id)s)")
            else:
                p.append(f"{a}.{field}=%({pfx}{field})s")
        if field in f.missing:
            p.append(f"NULLIF({a}.{field}, '') IS NULL")
    if f.exclude_ad_id:
        params[pfx + "xad"] = f.exclude_ad_id
        p.append(f"({a}.ad_id IS NOT NULL AND {a}.ad_id<>%({pfx}xad)s)")
    if f.exclude_browser:
        params[pfx + "xbr"] = f.exclude_browser
        p.append(f"{a}.browser IS DISTINCT FROM %({pfx}xbr)s")
    return " AND ".join(p)


# ---------- goals / funnel steps ----------
def get_goals(site: str) -> list[dict]:
    return fetchall("SELECT id,name,kind,match,is_primary,sort,meta_action_type FROM goals WHERE site_id=%(s)s "
                    "ORDER BY sort,id", {"s": site})


def primary_goal(site: str, goal_id: int | None = None) -> dict | None:
    goals = get_goals(site)
    if goal_id is not None:
        for g in goals:
            if g["id"] == goal_id:
                return g
        raise ValueError(f"unknown goal {goal_id}")
    for g in goals:
        if g["is_primary"]:
            return g
    return goals[0] if goals else None


def get_steps(site: str) -> list[dict]:
    return fetchall("SELECT idx,key,name,kind,match FROM funnel_steps WHERE site_id=%(s)s ORDER BY idx",
                    {"s": site})


def goal_sql(goal: dict | None, params: dict, a: str = "s", pname: str = "gm") -> str:
    """SQL boolean: session `a` reached goal (EXISTS subquery per metrics.md)."""
    if not goal:
        return "FALSE"
    params[pname] = goal["match"]
    if goal["kind"] == "page":
        return (f"EXISTS (SELECT 1 FROM events e WHERE e.session_id={a}.id AND e.type='page_view' "
                f"AND starts_with(e.path, %({pname})s))")
    return f"EXISTS (SELECT 1 FROM events e WHERE e.session_id={a}.id AND e.type=%({pname})s)"


def step_sql(step: dict, params: dict, a: str = "s", pname: str = "sm") -> str:
    if step["kind"] == "session" or not step.get("match"):
        return "TRUE"
    return goal_sql(step, params, a, pname)


def step_selects(steps: list[dict], params: dict, a: str = "s", pfx: str = "") -> list[str]:
    return [f"({step_sql(st, params, a, f'{pfx}st{st['idx']}')}) AS r{st['idx']}" for st in steps]


# ---------- formatting ----------
def iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return str(v)


def num(v, nd=2):
    return None if v is None else round(float(v), nd)


def delta(cur, prev):
    """Relative change for counts and money; null when the previous value is missing or zero."""
    if prev in (None, 0) or cur is None:
        return None
    return round((cur - prev) / prev, 4)


def delta_pp(cur, prev, prev_den):
    """Point difference for 0-1 rates; null when the previous rate has no base (denominator missing or zero)."""
    if prev_den in (None, 0) or prev is None or cur is None:
        return None
    return round(cur - prev, 4)


def ratio(a, b):
    return (a / b) if b else 0.0


def site_exists(site: str) -> bool:
    return fetchone("SELECT 1 FROM sites WHERE id=%(s)s", {"s": site}) is not None
