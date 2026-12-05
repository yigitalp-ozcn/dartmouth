"""Shared pieces: Filters, goal / funnel-step SQL helpers, formatting. No endpoint logic here."""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone

from ..db import fetchall, fetchone

UTC = timezone.utc
DEVICE_LABELS = {"mobile": "Mobil", "desktop": "Masaüstü", "tablet": "Tablet"}


def today() -> date:
    return datetime.now(UTC).date()


@dataclass
class Filters:
    site: str
    date_from: date | None = None
    date_to: date | None = None
    ad_id: str | None = None
    device: str | None = None
    goal_id: int | None = None
    # extra (used by cohort comparisons)
    exclude_ad_id: str | None = None   # only ad sessions of OTHER ads
    browser: str | None = None
    exclude_browser: str | None = None
    source: str | None = None

    def resolved(self) -> "Filters":
        to = self.date_to or today()
        frm = self.date_from or (to - timedelta(days=13))
        if frm > to:
            raise ValueError("from > to")
        return replace(self, date_from=frm, date_to=to)

    @property
    def days(self) -> int:
        r = self.resolved()
        return (r.date_to - r.date_from).days + 1

    def prev(self) -> "Filters":
        r = self.resolved()
        d = r.days
        pt = r.date_from - timedelta(days=1)
        return replace(r, date_from=pt - timedelta(days=d - 1), date_to=pt)

    def with_(self, **kw) -> "Filters":
        return replace(self, **kw)


def _ts(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=UTC)


def where(f: Filters, params: dict, a: str = "s", pfx: str = "", skip: tuple = ()) -> str:
    """WHERE fragment for sessions alias `a`. `skip` may contain 'ad_id', 'device'."""
    f = f.resolved()
    params.update({pfx + "site": f.site, pfx + "t0": _ts(f.date_from),
                   pfx + "t1": _ts(f.date_to + timedelta(days=1))})
    p = [f"{a}.site_id=%({pfx}site)s", f"{a}.started_at >= %({pfx}t0)s", f"{a}.started_at < %({pfx}t1)s"]
    if f.ad_id and "ad_id" not in skip:
        params[pfx + "ad"] = f.ad_id
        p.append(f"{a}.ad_id=%({pfx}ad)s")
    if f.exclude_ad_id:
        params[pfx + "xad"] = f.exclude_ad_id
        p.append(f"({a}.ad_id IS NOT NULL AND {a}.ad_id<>%({pfx}xad)s)")
    if f.device and "device" not in skip:
        params[pfx + "dev"] = f.device
        p.append(f"{a}.device=%({pfx}dev)s")
    if f.browser:
        params[pfx + "br"] = f.browser
        p.append(f"{a}.browser=%({pfx}br)s")
    if f.exclude_browser:
        params[pfx + "xbr"] = f.exclude_browser
        p.append(f"{a}.browser IS DISTINCT FROM %({pfx}xbr)s")
    if f.source:
        params[pfx + "src"] = f.source
        p.append(f"{a}.source=%({pfx}src)s")
    return " AND ".join(p)


# ---------- goals / funnel steps ----------
def get_goals(site: str) -> list[dict]:
    return fetchall("SELECT id,name,kind,match,is_primary,sort FROM goals WHERE site_id=%(s)s "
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
                f"AND e.path LIKE %({pname})s || '%%')")
    return f"EXISTS (SELECT 1 FROM events e WHERE e.session_id={a}.id AND e.type=%({pname})s)"


def step_sql(step: dict, params: dict, a: str = "s", pname: str = "sm") -> str:
    if step["kind"] == "session" or not step.get("match"):
        return "TRUE"
    params[pname] = step["match"]
    if step["kind"] == "page":
        return (f"EXISTS (SELECT 1 FROM events e WHERE e.session_id={a}.id AND e.type='page_view' "
                f"AND e.path LIKE %({pname})s || '%%')")
    return f"EXISTS (SELECT 1 FROM events e WHERE e.session_id={a}.id AND e.type=%({pname})s)"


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
    if prev in (None, 0):
        return None
    return round((cur - prev) / prev, 4)


def ratio(a, b):
    return (a / b) if b else 0.0


def site_exists(site: str) -> bool:
    return fetchone("SELECT 1 FROM sites WHERE id=%(s)s", {"s": site}) is not None
