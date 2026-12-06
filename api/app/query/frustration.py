"""Frustration score (contracts/metrics.md, "Frustration score"): rule-based 0-100 with fixed weights and an
explicit breakdown per session. `compute` is pure (events in, score + signals out); `score_sessions` writes it."""
import re
from datetime import datetime, timedelta, timezone

from ..db import conn, fetchall
from psycopg.types.json import Jsonb

UTC = timezone.utc
FRUSTRATED_MIN = 30            # a session with score >= 30 is "frustrated"
CLOSE_AFTER = timedelta(minutes=30)   # a session is closed after 30 minutes without events (tracker rule)
NIGHTLY_DAYS = 35              # the nightly job rescores sessions that started in the last 35 days

# signal -> (points per occurrence, cap); the table in metrics.md
WEIGHTS: dict[str, tuple[int, int]] = {
    "rage_click": (15, 45),
    "dead_click": (10, 30),
    "js_error": (20, 40),
    "api_error": (15, 30),
    "slow_load": (10, 20),
    "button_retry": (10, 20),
    "field_retry": (10, 20),
    "page_loop": (10, 20),
    "quick_skim": (15, 15),
    "low_activity": (5, 5),
}
SIGNALS = tuple(WEIGHTS)
TRACKER_SIGNALS = ("rage_click", "dead_click", "js_error", "api_error", "slow_load")

RETRY_MIN = 3          # clicks on the same button / field in one page view
LOOP_RETURNS = 2       # returns between the same two pages
SKIM_MIN_PAGES = 3
SKIM_SHARE = 0.6
SKIM_STAY_S = 2.0
SKIM_CLICKS = 2
IDLE_S = 10.0

CLICKS = ("click", "rage_click", "dead_click")
ACTIVITY = ("click", "rage_click", "dead_click", "scroll")
_FIELD = re.compile(r"^(input|select|textarea)\b")
_BUTTONISH = re.compile(r"^(button|a|summary)\b|\.(?:[\w-]*btn[\w-]*|[\w-]*button[\w-]*)\b|submit", re.I)


def _last_part(sel: str) -> str:
    return (sel or "").strip().split(" ")[-1]


def is_field(sel: str | None) -> bool:
    p = _last_part(sel or "")
    return bool(_FIELD.match(p)) and "submit" not in p and "button" not in p


def is_button(sel: str | None) -> bool:
    p = _last_part(sel or "")
    return bool(p) and not is_field(p) and bool(_BUTTONISH.search(p))


def _ts(v) -> datetime:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def _pv(e: dict) -> str | None:
    return ((e.get("props") or {}).get("page_view_id")) or None


def _page_views(evs: list[dict]) -> list[dict]:
    """[{id, path, start, end}] in order; an event belongs to the page view with its page_view_id, else to the last
    page view that started at or before it."""
    pvs = [e for e in evs if e["type"] == "page_view"]
    out = []
    for i, e in enumerate(pvs):
        out.append({"id": _pv(e) or f"#{i}", "path": e.get("path") or "", "start": e["ts"],
                    "end": pvs[i + 1]["ts"] if i + 1 < len(pvs) else None})
    return out


def _page_of(e: dict, pages: list[dict]) -> str | None:
    pid = _pv(e)
    if pid and any(p["id"] == pid for p in pages):
        return pid
    cur = None
    for p in pages:
        if p["start"] <= e["ts"]:
            cur = p["id"]
    return cur


def compute(events: list[dict], started_at, ended_at) -> tuple[int, dict]:
    """events: dicts with type, ts, path, selector, props. Returns (score, {signal: {count, points}})."""
    evs = sorted(({**e, "ts": _ts(e["ts"])} for e in events), key=lambda e: e["ts"])
    start, end = _ts(started_at), _ts(ended_at)
    counts: dict[str, int] = {k: 0 for k in SIGNALS}

    for e in evs:
        if e["type"] in TRACKER_SIGNALS:
            counts[e["type"]] += 1

    pages = _page_views(evs)

    # button / field retry: >= 3 clicks on the same selector in one page view (rage-clicked buttons excluded)
    clicks: dict[tuple, int] = {}
    raged: set[tuple] = set()
    for e in evs:
        if e["type"] not in ("click", "rage_click") or not e.get("selector"):
            continue
        key = (_page_of(e, pages), e["selector"])
        if e["type"] == "rage_click":
            raged.add(key)
        else:
            clicks[key] = clicks.get(key, 0) + 1
    for key, n in clicks.items():
        if n < RETRY_MIN:
            continue
        if is_field(key[1]):
            counts["field_retry"] += 1
        elif is_button(key[1]) and key not in raged:
            counts["button_retry"] += 1

    # page loop: returns between the same two pages (consecutive repeats collapsed)
    seq: list[str] = []
    for p in pages:
        if not seq or seq[-1] != p["path"]:
            seq.append(p["path"])
    returns: dict[frozenset, int] = {}
    for i in range(2, len(seq)):
        if seq[i] == seq[i - 2] and seq[i] != seq[i - 1]:
            pair = frozenset((seq[i], seq[i - 1]))
            returns[pair] = returns.get(pair, 0) + 1
    counts["page_loop"] = sum(1 for n in returns.values() if n >= LOOP_RETURNS)

    # quick skim: >= 3 page views, >= 60 % of them shorter than 2 s with fewer than 2 clicks
    if len(pages) >= SKIM_MIN_PAGES:
        quick = 0
        for p in pages:
            stop = p["end"] or end
            stay = (stop - p["start"]).total_seconds()
            n_clicks = sum(1 for e in evs if e["type"] in CLICKS and _page_of(e, pages) == p["id"])
            if stay < SKIM_STAY_S and n_clicks < SKIM_CLICKS:
                quick += 1
        if quick / len(pages) >= SKIM_SHARE:
            counts["quick_skim"] = 1

    # low activity: a gap > 10 s without a click or scroll (session start and end bound the gaps)
    marks = [start] + [e["ts"] for e in evs if e["type"] in ACTIVITY] + [end]
    marks.sort()
    counts["low_activity"] = sum(1 for a, b in zip(marks, marks[1:]) if (b - a).total_seconds() > IDLE_S)

    signals = {}
    for k, n in counts.items():
        if n:
            pts, cap = WEIGHTS[k]
            signals[k] = {"count": n, "points": min(cap, n * pts)}
    score = min(100, sum(v["points"] for v in signals.values()))
    return score, signals


def breakdown(signals: dict | None) -> list[dict]:
    """[{kind, count, points}] by points, highest first (session detail, agent)."""
    return sorted(({"kind": k, **v} for k, v in (signals or {}).items() if k in WEIGHTS),
                  key=lambda x: (-x["points"], SIGNALS.index(x["kind"])))


# ---------------- writing ----------------
def _events_of(c, ids: list[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {i: [] for i in ids}
    for r in c.execute("SELECT session_id, type, ts, path, selector, props FROM events WHERE session_id = ANY(%(i)s) "
                       "ORDER BY session_id, ts, id", {"i": ids}).fetchall():
        out[r["session_id"]].append(r)
    return out


def score_sessions(where_sql: str, params: dict, batch: int = 1000, now: datetime | None = None) -> int:
    """Score every closed session matching `where_sql` (alias s), in batches. Returns the number written."""
    now = now or datetime.now(UTC)
    params = {**params, "closed": now - CLOSE_AFTER, "lim": batch}
    done, last = 0, ""
    while True:
        with conn() as c:
            rows = c.execute(f"SELECT s.id, s.started_at, s.ended_at FROM sessions s WHERE {where_sql} "
                             f"AND s.ended_at < %(closed)s AND s.id > %(after)s ORDER BY s.id LIMIT %(lim)s",
                             {**params, "after": last}).fetchall()
            if not rows:
                return done
            evs = _events_of(c, [r["id"] for r in rows])
            with c.cursor() as cur:
                cur.executemany(
                    "UPDATE sessions SET frustration_score=%s, frustration_signals=%s, frustration_at=%s WHERE id=%s",
                    [(sc, Jsonb(sig), now, r["id"]) for r in rows
                     for sc, sig in [compute(evs[r["id"]], r["started_at"], r["ended_at"])]])
            done += len(rows)
            last = rows[-1]["id"]


def score_pending(now: datetime | None = None, batch: int = 1000) -> int:
    """Closed sessions never scored, or changed after their last score."""
    return score_sessions("(s.frustration_at IS NULL OR s.frustration_at < s.ended_at)", {}, batch, now)


def rescore_recent(days: int = NIGHTLY_DAYS, now: datetime | None = None, site: str | None = None) -> int:
    now = now or datetime.now(UTC)
    w, p = "s.started_at >= %(since)s", {"since": now - timedelta(days=days)}
    if site:
        w, p = w + " AND s.site_id=%(site)s", {**p, "site": site}
    return score_sessions(w, p, now=now)


def rescore_all(site: str | None = None, now: datetime | None = None) -> int:
    return score_sessions("s.site_id=%(site)s" if site else "TRUE", {"site": site} if site else {}, now=now)


def signal_share(site_filter_sql: str, params: dict) -> list[dict]:
    """Per signal: scored sessions of the population that have it (used by the agent tool)."""
    sel = ", ".join(f"count(*) FILTER (WHERE s.frustration_signals ? '{k}') AS {k}" for k in SIGNALS)
    r = fetchall(f"SELECT count(s.frustration_score) AS scored, {sel} FROM sessions s WHERE {site_filter_sql}", params)[0]
    n = r["scored"]
    return [{"kind": k, "sessions": r[k], "share": round(r[k] / n, 4) if n else None} for k in SIGNALS if r[k]]
