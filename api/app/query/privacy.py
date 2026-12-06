"""Privacy: consent mode, retention and visitor data requests (metrics.md "Consent mode", "Retention",
"Visitor data request"). Deletions log counts only, never a visitor id."""
import shutil
from datetime import datetime, timedelta

from ..config import DATA_DIR
from ..db import conn, fetchall, fetchone
from .core import UTC, iso

CONSENT_MODES = ("persistent", "ask_first", "daily")
RETENTION_DAYS = (30, 90, 180, 365, 730)
RECORDING_RETENTION_DAYS = (30, 60, 90)


def consent_mode(site: str) -> str | None:
    r = fetchone("SELECT consent_mode FROM sites WHERE id=%(s)s", {"s": site})
    return r["consent_mode"] if r else None


def privacy_info(site: str) -> dict:
    r = fetchone("SELECT consent_mode, consent_mode_changed_at FROM sites WHERE id=%(s)s", {"s": site}) or {}
    return {"consent_mode": r.get("consent_mode", "persistent"), "consent_mode_changed_at": iso(r.get("consent_mode_changed_at"))}


def check_periods(retention_days: int | None, recording_retention_days: int | None) -> None:
    if retention_days is not None and retention_days not in RETENTION_DAYS:
        raise ValueError("retention_days must be 30|90|180|365|730")
    if recording_retention_days is not None and recording_retention_days not in RECORDING_RETENTION_DAYS:
        raise ValueError("recording_retention_days must be 30|60|90")


def _periods(site: str, retention_days: int | None, recording_retention_days: int | None) -> tuple[int, int]:
    check_periods(retention_days, recording_retention_days)
    r = fetchone("SELECT retention_days, recording_retention_days FROM sites WHERE id=%(s)s", {"s": site})
    if not r:
        raise ValueError("unknown site")
    return retention_days or r["retention_days"], recording_retention_days or r["recording_retention_days"]


def _cuts(days: int, rec_days: int, now: datetime | None) -> tuple[datetime, datetime]:
    now = (now or datetime.now(UTC)).astimezone(UTC)
    return now - timedelta(days=days), now - timedelta(days=rec_days)


_RETAINABLE = "NOT (is_synthetic AND EXISTS (SELECT 1 FROM sites site WHERE site.id=sessions.site_id AND site.is_sample))"
_PREVIEW = """
WITH eligible AS (SELECT * FROM sessions WHERE site_id=%(s)s AND """ + _RETAINABLE + """),
old AS (SELECT id, visitor_id FROM eligible WHERE started_at < %(cut)s)
SELECT (SELECT count(*) FROM old) AS sessions,
       (SELECT count(*) FROM events e JOIN old ON old.id=e.session_id) AS events,
       (SELECT count(*) FROM eligible s WHERE s.started_at < GREATEST(%(cut)s, %(rcut)s)
          AND EXISTS (SELECT 1 FROM recording_chunks rc WHERE rc.session_id=s.id)) AS recordings,
       (SELECT count(DISTINCT old.visitor_id) FROM old WHERE NOT EXISTS (
           SELECT 1 FROM sessions k WHERE k.site_id=%(s)s AND k.visitor_id=old.visitor_id
             AND NOT EXISTS (SELECT 1 FROM old o WHERE o.id=k.id))) AS visitors
"""


def retention_preview(site: str, retention_days: int | None = None, recording_retention_days: int | None = None,
                      now: datetime | None = None) -> dict:
    """What these periods would delete now (the preview the panel shows before shortening)."""
    days, rec = _periods(site, retention_days, recording_retention_days)
    cut, rcut = _cuts(days, rec, now)
    r = fetchone(_PREVIEW, {"s": site, "cut": cut, "rcut": rcut})
    return {k: int(r[k]) for k in ("sessions", "events", "recordings", "visitors")}


def _remove_files(session_ids: list[str]) -> None:
    root = DATA_DIR / "recordings"
    for sid in session_ids:
        shutil.rmtree(root / sid, ignore_errors=True)


RETENTION_BATCH = 5000  # sessions per transaction: /collect never waits behind one long delete
RETENTION_LOCK_NS = 7311  # advisory lock namespace (second key = hashtext(site)); seed restoration takes it too


def site_lock(c, site: str) -> None:
    """Per-site advisory lock for the current transaction: retention batches and seed restoration of one site
    never interleave, while ingestion (row locks only) is never blocked by it."""
    c.execute("SELECT pg_advisory_xact_lock(%s, hashtext(%s))", (RETENTION_LOCK_NS, site))


def _delete_old_batch(site: str, p: dict, batch: int) -> tuple[list[str], int, int, int]:
    """One transaction: up to `batch` expired sessions with their events and chunks (cascade) and orphan visitors."""
    with conn() as c, c.transaction():
        site_lock(c, site)
        ids = [r["id"] for r in c.execute(
            "SELECT id FROM sessions WHERE site_id=%(s)s AND started_at < %(cut)s AND " + _RETAINABLE
            + " ORDER BY started_at LIMIT %(n)s", {**p, "n": batch}).fetchall()]
        if not ids:
            return [], 0, 0, 0
        with_rec = c.execute("SELECT count(DISTINCT session_id) AS n FROM recording_chunks WHERE session_id = ANY(%(ids)s)",
                             {"ids": ids}).fetchone()["n"]
        events = c.execute("SELECT count(*) AS n FROM events WHERE session_id = ANY(%(ids)s)", {"ids": ids}).fetchone()["n"]
        vids = [r["visitor_id"] for r in c.execute(
            "SELECT DISTINCT visitor_id FROM sessions WHERE id = ANY(%(ids)s)", {"ids": ids}).fetchall()]
        # CAPI rows and matching data of these sessions go with them (metrics.md, "Meta Pixel and Conversions API")
        c.execute("DELETE FROM capi_outbox WHERE session_id = ANY(%(ids)s)", {"ids": ids})
        c.execute("DELETE FROM capi_session_ctx WHERE session_id = ANY(%(ids)s)", {"ids": ids})
        c.execute("DELETE FROM sessions WHERE id = ANY(%(ids)s)", {"ids": ids})   # events, chunks cascade
        visitors = c.execute(
            "DELETE FROM visitors v WHERE v.site_id=%(s)s AND v.id = ANY(%(v)s) AND NOT EXISTS "
            "(SELECT 1 FROM sessions k WHERE k.site_id=%(s)s AND k.visitor_id=v.id)", {"s": site, "v": vids}).rowcount
    return ids, int(with_rec), int(events), visitors


def _expire_recordings_batch(site: str, p: dict, batch: int) -> list[str]:
    """One transaction: up to `batch` sessions whose recordings are past the recording period (rows stay)."""
    with conn() as c, c.transaction():
        site_lock(c, site)
        ids = [r["id"] for r in c.execute(
            "SELECT s.id FROM sessions s WHERE s.site_id=%(s)s AND s.started_at < %(rcut)s AND s.started_at >= %(cut)s "
            "AND NOT (s.is_synthetic AND EXISTS (SELECT 1 FROM sites site WHERE site.id=s.site_id AND site.is_sample)) "
            "AND EXISTS (SELECT 1 FROM recording_chunks rc WHERE rc.session_id=s.id) LIMIT %(n)s", {**p, "n": batch}).fetchall()]
        if ids:
            c.execute("DELETE FROM recording_chunks WHERE session_id = ANY(%(ids)s)", {"ids": ids})
            c.execute("UPDATE sessions SET has_recording=false, has_full_snapshot=false, recording_deleted_at=now() "
                      "WHERE id = ANY(%(ids)s)", {"ids": ids})
    return ids


def apply_retention(site: str, now: datetime | None = None, batch: int = RETENTION_BATCH) -> dict:
    """Delete what the site's periods no longer keep, in batches of `batch` sessions (one short transaction each,
    under the site's advisory lock; no table lock), remove files after each commit, then log the counts once."""
    days, rec = _periods(site, None, None)
    cut, rcut = _cuts(days, rec, now)
    p = {"s": site, "cut": cut, "rcut": rcut}
    out = {"sessions": 0, "events": 0, "recordings": 0, "visitors": 0}
    while True:
        ids, with_rec, events, visitors = _delete_old_batch(site, p, batch)
        if not ids:
            break
        _remove_files(ids)
        out["sessions"] += len(ids)
        out["events"] += events
        out["recordings"] += with_rec
        out["visitors"] += visitors
        if len(ids) < batch:
            break
    while True:
        ids = _expire_recordings_batch(site, p, batch)
        if not ids:
            break
        _remove_files(ids)
        out["recordings"] += len(ids)
        if len(ids) < batch:
            break
    if out["sessions"] or out["recordings"]:
        with conn() as c:
            c.execute("INSERT INTO privacy_log (site_id, action, sessions_deleted, events_deleted, recordings_deleted) "
                      "VALUES (%(s)s, 'retention', %(n)s, %(e)s, %(r)s)",
                      {"s": site, "n": out["sessions"], "e": out["events"], "r": out["recordings"]})
    return out


def apply_retention_all(now: datetime | None = None) -> dict:
    return {r["id"]: apply_retention(r["id"], now) for r in fetchall("SELECT id FROM sites ORDER BY id")}


def visitor_export(site: str, visitor_id: str) -> dict | None:
    v = fetchone("SELECT id, first_seen, first_ad_id, first_source FROM visitors WHERE site_id=%(s)s AND id=%(v)s",
                 {"s": site, "v": visitor_id})
    sess = fetchall("SELECT id, started_at, ended_at, landing_path, source, ad_id, utm_source, utm_medium, utm_campaign, "
                    "device, browser, os, has_recording FROM sessions WHERE site_id=%(s)s AND visitor_id=%(v)s "
                    "ORDER BY started_at, id", {"s": site, "v": visitor_id})
    if not v and not sess:
        return None
    evs = fetchall("SELECT session_id, ts, type, path, title, selector, text, props FROM events "
                   "WHERE session_id = ANY(%(ids)s) ORDER BY ts, id", {"ids": [s["id"] for s in sess]})
    by: dict[str, list] = {}
    for e in evs:
        by.setdefault(e["session_id"], []).append({"ts": iso(e["ts"]), "type": e["type"], "path": e["path"], "title": e["title"],
                                                   "selector": e["selector"], "text": e["text"], "props": e["props"]})
    return {"visitor": {"id": visitor_id, "first_seen": iso(v["first_seen"]) if v else None,
                        "first_ad_id": v["first_ad_id"] if v else None, "first_source": v["first_source"] if v else None},
            "sessions": [{**{k: (iso(s[k]) if k in ("started_at", "ended_at") else s[k]) for k in s},
                          "events": by.get(s["id"], [])} for s in sess]}


def visitor_delete(site: str, visitor_id: str) -> dict | None:
    with conn() as c, c.transaction():
        ids = [r["id"] for r in c.execute("SELECT id FROM sessions WHERE site_id=%(s)s AND visitor_id=%(v)s",
                                          {"s": site, "v": visitor_id}).fetchall()]
        has_v = c.execute("SELECT 1 FROM visitors WHERE site_id=%(s)s AND id=%(v)s", {"s": site, "v": visitor_id}).fetchone()
        if not ids and not has_v:
            return None
        events = c.execute("SELECT count(*) AS n FROM events WHERE session_id = ANY(%(ids)s)", {"ids": ids}).fetchone()["n"]
        recs = c.execute("SELECT count(DISTINCT session_id) AS n FROM recording_chunks WHERE session_id = ANY(%(ids)s)",
                         {"ids": ids}).fetchone()["n"]
        # CAPI rows and matching data of these sessions go with them (metrics.md, "Meta Pixel and Conversions API")
        c.execute("DELETE FROM capi_outbox WHERE session_id = ANY(%(ids)s)", {"ids": ids})
        c.execute("DELETE FROM capi_session_ctx WHERE session_id = ANY(%(ids)s)", {"ids": ids})
        c.execute("DELETE FROM sessions WHERE id = ANY(%(ids)s)", {"ids": ids})
        c.execute("DELETE FROM visitors WHERE site_id=%(s)s AND id=%(v)s", {"s": site, "v": visitor_id})
        out = {"sessions": len(ids), "events": int(events), "recordings": int(recs)}
        c.execute("INSERT INTO privacy_log (site_id, action, sessions_deleted, events_deleted, recordings_deleted) "
                  "VALUES (%(s)s, 'visitor_delete', %(n)s, %(e)s, %(r)s)",
                  {"s": site, "n": out["sessions"], "e": out["events"], "r": out["recordings"]})
    _remove_files(ids)
    return out


def privacy_log(site: str, limit: int = 50) -> list[dict]:
    return [{"at": iso(r["at"]), "action": r["action"], "sessions": r["sessions_deleted"], "events": r["events_deleted"],
             "recordings": r["recordings_deleted"]}
            for r in fetchall("SELECT * FROM privacy_log WHERE site_id=%(s)s ORDER BY at DESC, id DESC LIMIT %(l)s",
                              {"s": site, "l": limit})]
