"""Review-first cleanup of equal/lower demo scroll events. Never deletes sessions or recordings.

  python -m app.maintenance.scroll_duplicates --output review.json
  python -m app.maintenance.scroll_duplicates --apply --manifest review.json

The second command is only for an explicitly approved manifest. A fresh snapshot
must match every reviewed event and session counter or the transaction aborts.
Apply briefly blocks writes to sessions, events and recording_chunks while it
validates and deletes the reviewed demo event IDs (10-second lock timeout).
"""
import argparse
import hashlib
import json
from pathlib import Path

from ..db import conn
from ..pageviews import instance_keys, scroll_depth

PRESERVED_SESSION = "s-d702a5b5-47fc-49a0-96d5-3a573635730b"


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def build_manifest(events: list[dict], sessions: list[dict], recordings: list[dict]) -> dict:
    candidates, ambiguous = [], []
    by_session = {}
    for event in events:
        by_session.setdefault(event["session_id"], []).append(event)
    for session_id, rows in by_session.items():
        maxima = {}
        for event, key in zip(rows, instance_keys(rows)):
            if event["type"] != "scroll":
                continue
            depth = scroll_depth(event)
            if key is None or depth is None:
                ambiguous.append(event["id"])
                continue
            previous = maxima.get(key, -1)
            if depth <= previous:
                candidates.append({"id": event["id"], "session_id": session_id, "path": event["path"],
                                   "depth": depth, "previous_depth": previous, "instance": key,
                                   "ts": str(event["ts"])})
            else:
                maxima[key] = depth
    counts = {}
    for event in events:
        counts[event["session_id"]] = counts.get(event["session_id"], 0) + 1
    removed = {}
    for event in candidates:
        removed[event["session_id"]] = removed.get(event["session_id"], 0) + 1
    fingerprint = hashlib.sha256(_json({"events": events, "sessions": sessions, "recordings": recordings}).encode()).hexdigest()
    return {"version": 1, "site": "demo", "fingerprint": fingerprint,
            "summary": {"events": len(events), "scrolls": sum(e["type"] == "scroll" for e in events),
                        "duplicates": len(candidates), "ambiguous_skipped": len(ambiguous),
                        "sessions": len(sessions), "recording_chunks": sum(r["chunks"] for r in recordings)},
            "candidates": candidates, "ambiguous_event_ids": ambiguous,
            "counters": [{"session_id": sid, "before": counts[sid], "after": counts[sid] - n}
                         for sid, n in sorted(removed.items())],
            "preserved_session": next((s for s in sessions if s["id"] == PRESERVED_SESSION), None),
            "preserves": "All sessions and recording chunks/files; only listed demo scroll event IDs may be removed."}


def plan(c) -> dict:
    sessions = c.execute("SELECT id,event_count,is_synthetic,has_recording,has_full_snapshot FROM sessions "
                         "WHERE site_id='demo' ORDER BY id").fetchall()
    events = c.execute("SELECT e.id,e.session_id,e.ts,e.type,e.path,e.scroll_pct,e.props FROM events e "
                       "JOIN sessions s ON s.id=e.session_id WHERE e.site_id='demo' AND s.site_id='demo' "
                       "ORDER BY e.session_id,e.ts,e.id").fetchall()
    recordings = c.execute("SELECT s.id,count(r.seq)::int AS chunks FROM sessions s LEFT JOIN recording_chunks r "
                           "ON r.session_id=s.id WHERE s.site_id='demo' GROUP BY s.id ORDER BY s.id").fetchall()
    return build_manifest(events, sessions, recordings)


def apply_manifest(reviewed: dict) -> dict:
    if reviewed.get("version") != 1 or reviewed.get("site") != "demo":
        raise ValueError("Only a version 1, demo-scoped reviewed manifest is accepted")
    with conn() as c, c.transaction():
        c.execute("SET LOCAL lock_timeout='10s'")
        # Same ordering as the sample lifecycle maintenance lock; blocks new
        # sessions/chunks as well as updates while the snapshot is revalidated.
        c.execute("LOCK TABLE sessions, events, recording_chunks IN SHARE ROW EXCLUSIVE MODE")
        c.execute("SELECT id FROM sessions WHERE site_id='demo' ORDER BY id FOR UPDATE").fetchall()
        fresh = plan(c)
        if _json(fresh) != _json(reviewed):
            raise ValueError("Reviewed manifest is stale or changed; run a fresh dry run and obtain approval again")
        event_ids = [row["id"] for row in fresh["candidates"]]
        session_ids = sorted({row["session_id"] for row in fresh["candidates"]})
        deleted = []
        if event_ids:
            deleted = c.execute("DELETE FROM events WHERE site_id='demo' AND type='scroll' "
                                "AND id=ANY(%s) RETURNING id", (event_ids,)).fetchall()
            if len(deleted) != len(event_ids):
                raise ValueError("Candidate count changed; refusing partial cleanup")
            c.execute("UPDATE sessions s SET event_count=(SELECT count(*) FROM events e WHERE e.session_id=s.id) "
                      "WHERE s.site_id='demo' AND s.id=ANY(%s)", (session_ids,))
        return {"deleted_event_ids": sorted(r["id"] for r in deleted), "remaining": plan(c)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the dry-run JSON for review")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--manifest", type=Path, help="The exact previously reviewed dry-run JSON")
    args = parser.parse_args()
    if args.apply:
        if not args.manifest or args.output:
            parser.error("--apply requires --manifest and cannot use --output")
        result = apply_manifest(json.loads(args.manifest.read_text(encoding="utf-8")))
    else:
        if args.manifest:
            parser.error("--manifest is only used with --apply")
        with conn() as c, c.transaction():
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            result = plan(c)
        if args.output:
            args.output.write_text(_json(result) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
