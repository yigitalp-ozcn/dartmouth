"""Clean data collected before the data-quality rules existed (contracts/metrics.md, "Countable sessions";
contracts/api.md, "Site boundary").

  python -m app.maintenance.cleanup            dry run: print what would change, change nothing
  python -m app.maintenance.cleanup --apply    apply it (one transaction; recording files removed after commit)

Steps (seeded sessions are never touched):
  1. delete sessions whose stored browser is a tool or crawler (the user agent itself is not stored), and sessions
     whose id or visitor id marks a diagnostic / e2e run; their recording folders go too
  2. a session whose landing host is not allowed for its site moves, with its events, recording and visitor, to the
     one other site that allows that host (e.g. a /store visit -> demo); with no such site it is deleted
  3. has_full_snapshot from the stored recording chunks (rrweb event type 2)
  4. first_event_at = NULL for sites left without a countable session
"""
import gzip
import json
import re
import shutil
import sys
from pathlib import Path

from ..collect.routes import BOT_UA_RE, host_allowed, norm_host
from ..config import DATA_DIR
from ..db import conn, fetchall
from ..query.core import countable

# ua-parser family names of tools that BOT_UA_RE (written for raw user agents) does not catch
TOOL_FAMILIES = re.compile(r"python|java|apache-httpclient|libwww|scrapy|postman|insomnia", re.I)
TEST_ID = re.compile(r"(^|[-_.:])(diag|e2e|test)([-_.:]|$)", re.I)


def _is_tool(browser: str | None) -> bool:
    b = (browser or "").strip()
    return bool(b) and bool(BOT_UA_RE.search(b) or TOOL_FAMILIES.search(b))


def _playable(session_id: str) -> bool:
    root = (DATA_DIR / "recordings").resolve()
    paths = [Path(r["path"]) for r in fetchall(
        "SELECT path FROM recording_chunks WHERE session_id=%(i)s ORDER BY seq", {"i": session_id})]
    for p in paths or sorted((root / session_id).glob("*.json.gz")):
        try:
            if root not in p.resolve().parents or not p.is_file():
                continue
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        events = data.get("events", []) if isinstance(data, dict) else data
        if any(isinstance(e, dict) and e.get("type") == 2 for e in events):
            return True
    return False


def _target(sites: dict, row: dict, host: str | None) -> str | None:
    """The one other site that allows this host, or None (no site, or ambiguous)."""
    hits = [sid for sid, s in sites.items() if sid != row["site_id"] and host_allowed(s, host)]
    return hits[0] if len(hits) == 1 else None


def plan() -> dict:
    sites = {r["id"]: r for r in fetchall("SELECT id, name, domain, extra_domains FROM sites")}
    rows = fetchall("SELECT id, site_id, visitor_id, browser, landing_url, is_synthetic, has_recording, "
                    "has_full_snapshot, started_at, ended_at FROM sessions")
    delete, move, snap_on, snap_off = [], [], [], []
    for r in rows:
        if r["is_synthetic"]:
            continue
        site = sites.get(r["site_id"])
        host = norm_host(r["landing_url"])
        if _is_tool(r["browser"]):
            delete.append({**r, "reason": f"tool browser {r['browser']!r}"})
            continue
        if TEST_ID.search(r["id"]) or TEST_ID.search(r["visitor_id"] or ""):
            delete.append({**r, "reason": "diagnostic / e2e id"})
            continue
        if site and r["landing_url"] and not host_allowed(site, host):
            target = _target(sites, r, host)
            if target:
                move.append({**r, "target": target})
            else:
                delete.append({**r, "reason": f"host {host!r} not allowed by any site"})
                continue
        if r["has_recording"]:
            ok = _playable(r["id"])
            if ok and not r["has_full_snapshot"]:
                snap_on.append(r)
            elif not ok and r["has_full_snapshot"]:
                snap_off.append(r)
    return {"sites": sites, "delete": delete, "move": move, "snap_on": snap_on, "snap_off": snap_off}


def _dur(r) -> int:
    return int((r["ended_at"] - r["started_at"]).total_seconds()) if r.get("ended_at") and r.get("started_at") else 0


def _ids(rs):
    return [r["id"] for r in rs]


def apply(p: dict) -> list[str]:
    """Apply a plan; returns the site ids whose first_event_at was reset."""
    reset: list[str] = []
    with conn() as c, c.transaction():
        for r in p["move"]:  # session, its events and (if it has no other session left behind) its visitor
            c.execute("UPDATE sessions SET site_id=%(t)s WHERE id=%(i)s", {"t": r["target"], "i": r["id"]})
            c.execute("UPDATE events SET site_id=%(t)s WHERE session_id=%(i)s", {"t": r["target"], "i": r["id"]})
            c.execute("UPDATE visitors v SET site_id=%(t)s WHERE v.id=%(v)s AND NOT EXISTS "
                      "(SELECT 1 FROM sessions s WHERE s.visitor_id=v.id AND s.site_id<>%(t)s)",
                      {"t": r["target"], "v": r["visitor_id"]})
        if p["snap_on"]:
            c.execute("UPDATE sessions SET has_full_snapshot=true WHERE id = ANY(%s)", (_ids(p["snap_on"]),))
        if p["snap_off"]:
            c.execute("UPDATE sessions SET has_full_snapshot=false WHERE id = ANY(%s)", (_ids(p["snap_off"]),))
        if p["delete"]:
            vids = list({r["visitor_id"] for r in p["delete"]})
            c.execute("DELETE FROM sessions WHERE id = ANY(%s)", (_ids(p["delete"]),))  # events, chunks cascade
            c.execute("DELETE FROM visitors v WHERE v.id = ANY(%s) AND NOT EXISTS "
                      "(SELECT 1 FROM sessions s WHERE s.visitor_id=v.id)", (vids,))
        reset = [r["id"] for r in c.execute(
            f"UPDATE sites t SET first_event_at=NULL WHERE first_event_at IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM sessions s WHERE s.site_id=t.id AND {countable('s')}) RETURNING id").fetchall()]
    for sid in _ids(p["delete"]):
        shutil.rmtree(DATA_DIR / "recordings" / sid, ignore_errors=True)
    return reset


def report(p: dict) -> str:
    def line(title, rs, show):
        out = [f"{title}: {len(rs)}"]
        out += [f"  - {r['site_id']} {r['id']} {show(r)}" for r in rs[:20]]
        if len(rs) > 20:
            out.append(f"  … {len(rs) - 20} more")
        return out

    def meta(r):
        when = r["started_at"].strftime("%Y-%m-%d %H:%M UTC") if r.get("started_at") else "?"
        return f"{when}, {_dur(r)}s, recording={'yes' if r['has_recording'] else 'no'}"

    lines = []
    lines += line("1. delete", p["delete"], lambda r: f"({r['reason']}; {meta(r)})")
    lines += line("2. move to the site that allows the host", p["move"],
                  lambda r: f"-> {r['target']} (host={norm_host(r['landing_url'])!r}; {meta(r)})")
    lines += line("3a. has_full_snapshot -> true", p["snap_on"], lambda r: "")
    lines += line("3b. has_full_snapshot -> false (recording not playable)", p["snap_off"], lambda r: "")
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    p = plan()
    print(report(p))
    if "--apply" not in argv:
        print("\nDry run: nothing changed. Run with --apply to apply.")
        return
    reset = apply(p)
    print(f"\nApplied. first_event_at reset for: {reset or 'none'}")


if __name__ == "__main__":
    main(sys.argv[1:])
