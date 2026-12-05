"""Clean data collected before the data-quality rules existed (contracts/metrics.md, "Countable sessions";
contracts/api.md, "Site boundary").

  python -m app.maintenance.cleanup            dry run: print what would change, change nothing
  python -m app.maintenance.cleanup --apply    apply it (one transaction; recording files removed after commit)

Steps:
  1. is_bot  for sessions whose stored browser is a tool or crawler (the user agent itself is not stored)
  2. is_test for sessions whose id or visitor id marks a diagnostic / e2e run
  3. delete sessions whose landing URL host is not allowed for their site (seeded sessions are kept)
  4. has_full_snapshot from the stored recording chunks (rrweb event type 2)
  5. first_event_at = NULL for sites left without a countable session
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


def plan() -> dict:
    sites = {r["id"]: r for r in fetchall("SELECT id, name, domain, extra_domains FROM sites")}
    rows = fetchall("SELECT id, site_id, visitor_id, browser, landing_url, is_bot, is_test, is_synthetic, "
                    "has_recording, has_full_snapshot FROM sessions")
    bots, tests, foreign, snap_on, snap_off = [], [], [], [], []
    for r in rows:
        site = sites.get(r["site_id"])
        if not r["is_synthetic"] and site and r["landing_url"] and not host_allowed(site, norm_host(r["landing_url"])):
            foreign.append(r)
            continue
        if not r["is_bot"] and _is_tool(r["browser"]):
            bots.append(r)
        if not r["is_test"] and (TEST_ID.search(r["id"]) or TEST_ID.search(r["visitor_id"] or "")):
            tests.append(r)
        if r["has_recording"]:
            ok = _playable(r["id"])
            if ok and not r["has_full_snapshot"]:
                snap_on.append(r)
            elif not ok and r["has_full_snapshot"]:
                snap_off.append(r)
    return {"sites": sites, "bots": bots, "tests": tests, "foreign": foreign, "snap_on": snap_on, "snap_off": snap_off}


def _ids(rs):
    return [r["id"] for r in rs]


def apply(p: dict) -> list[str]:
    """Apply a plan; returns the site ids whose first_event_at was reset."""
    reset: list[str] = []
    with conn() as c, c.transaction():
        if p["bots"]:
            c.execute("UPDATE sessions SET is_bot=true WHERE id = ANY(%s)", (_ids(p["bots"]),))
        if p["tests"]:
            c.execute("UPDATE sessions SET is_test=true WHERE id = ANY(%s)", (_ids(p["tests"]),))
        if p["snap_on"]:
            c.execute("UPDATE sessions SET has_full_snapshot=true WHERE id = ANY(%s)", (_ids(p["snap_on"]),))
        if p["snap_off"]:
            c.execute("UPDATE sessions SET has_full_snapshot=false WHERE id = ANY(%s)", (_ids(p["snap_off"]),))
        if p["foreign"]:
            gone = _ids(p["foreign"])
            vids = list({r["visitor_id"] for r in p["foreign"]})
            c.execute("DELETE FROM sessions WHERE id = ANY(%s)", (gone,))  # events, chunks cascade
            c.execute("DELETE FROM visitors v WHERE v.id = ANY(%s) AND NOT EXISTS "
                      "(SELECT 1 FROM sessions s WHERE s.visitor_id=v.id)", (vids,))
        reset = [r["id"] for r in c.execute(
            f"UPDATE sites t SET first_event_at=NULL WHERE first_event_at IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM sessions s WHERE s.site_id=t.id AND {countable('s')}) RETURNING id").fetchall()]
    for sid in _ids(p["foreign"]):
        shutil.rmtree(DATA_DIR / "recordings" / sid, ignore_errors=True)
    return reset


def report(p: dict) -> str:
    def line(title, rs, show):
        out = [f"{title}: {len(rs)}"]
        out += [f"  - {r['site_id']} {r['id']} {show(r)}" for r in rs[:20]]
        if len(rs) > 20:
            out.append(f"  … {len(rs) - 20} more")
        return out

    lines = []
    lines += line("1. is_bot (tool browser)", p["bots"], lambda r: f"browser={r['browser']!r}")
    lines += line("2. is_test (diag/e2e id)", p["tests"], lambda r: f"visitor={r['visitor_id']!r}")
    lines += line("3. delete (host not allowed)", p["foreign"],
                  lambda r: f"host={norm_host(r['landing_url'])!r} allowed={sorted(_allowed(p, r))}")
    lines += line("4a. has_full_snapshot -> true", p["snap_on"], lambda r: "")
    lines += line("4b. has_full_snapshot -> false (recording not playable)", p["snap_off"], lambda r: "")
    return "\n".join(lines)


def _allowed(p, r):
    s = p["sites"][r["site_id"]]
    return {norm_host(d) for d in [s["domain"], *(s["extra_domains"] or [])]}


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
