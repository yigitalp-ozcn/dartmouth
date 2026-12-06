"""Read-only restoration manifest and explicit application of the reviewed snapshot.

Never initializes a schema, creates directories, or contacts Meta during a preview.
"""
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from ..config import DATA_DIR
from ..db import conn
from .gen import SITE, generate, write_generated

TABLES = ("sites", "visitors", "sessions", "events", "recording_chunks", "goals", "funnel_steps", "findings",
          "agent_threads", "agent_messages", "meta_connections", "meta_oauth_states", "meta_ad_accounts",
          "meta_campaigns", "meta_adsets", "meta_ads", "meta_insights_daily")
VERSION = 1


def lock_tables(c):
    from ..query.privacy import site_lock
    c.execute("SET LOCAL lock_timeout='10s'")
    site_lock(c, SITE)  # never interleaves with a retention batch of the sample site
    c.execute("LOCK TABLE " + ",".join(TABLES) + " IN SHARE ROW EXCLUSIVE MODE")


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _file_digest(folder: Path):
    root = DATA_DIR.resolve()
    if not folder.exists():
        return {"files": 0, "sha256": _digest([])}
    entries = []
    for path in sorted(folder.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("Unsafe recording/template path")
        if path.is_file():
            entries.append((str(path.relative_to(folder)), hashlib.sha256(path.read_bytes()).hexdigest()))
    return {"files": len(entries), "sha256": _digest(entries)}


ID_SAMPLE_MAX = 200
# Row identity per table for the plan's affected-row lists.
ID_EXPR = {"sites": "t.id", "visitors": "t.id", "sessions": "t.id", "events": "t.id::text",
           "recording_chunks": "t.session_id||':'||t.seq", "goals": "t.id::text", "funnel_steps": "t.idx::text",
           "findings": "t.id::text", "agent_threads": "t.id::text", "agent_messages": "t.id::text",
           "meta_connections": "t.site_id", "meta_oauth_states": "t.state", "meta_ad_accounts": "t.id",
           "meta_campaigns": "t.id", "meta_adsets": "t.id", "meta_ads": "t.id", "meta_insights_daily": "t.ad_id||':'||t.date"}
SYNTHETIC = "t.site_id='demo' AND t.is_synthetic"
SYNTHETIC_SESSIONS = "SELECT id FROM sessions WHERE site_id='demo' AND is_synthetic"
# Rows the restoration replaces or rewrites (everything else in the demo site is only read).
AFFECTED = {
    "sites": "t.id='demo'",
    "sessions": SYNTHETIC,
    "events": f"t.session_id IN ({SYNTHETIC_SESSIONS})",
    "recording_chunks": f"t.session_id IN ({SYNTHETIC_SESSIONS})",
    "visitors": f"t.site_id='demo' AND t.id IN (SELECT visitor_id FROM sessions WHERE site_id='demo' AND is_synthetic) "
                f"AND NOT EXISTS (SELECT 1 FROM sessions k WHERE k.visitor_id=t.id AND NOT k.is_synthetic)",
    "goals": "t.site_id='demo'",
    "funnel_steps": "t.site_id='demo'",
    "findings": "t.site_id='demo' AND t.origin='seed'",
    "meta_connections": "t.site_id='demo'", "meta_oauth_states": "t.site_id='demo'", "meta_ad_accounts": "t.site_id='demo'",
    "meta_campaigns": "t.site_id='demo'", "meta_adsets": "t.site_id='demo'", "meta_ads": "t.site_id='demo'",
    "meta_insights_daily": "t.site_id='demo'",
}


def _site_condition(table, inside=True):
    """Rows of one table inside (or outside) the demo site."""
    if table == "sites":
        condition = "t.id='demo'"
    elif table == "recording_chunks":
        condition = "t.session_id IN (SELECT id FROM sessions WHERE site_id='demo')"
    elif table == "agent_messages":
        condition = "t.thread_id IN (SELECT id FROM agent_threads WHERE site_id='demo')"
    else:
        condition = "t.site_id='demo'"
    return condition if inside else f"NOT ({condition})"


def outside_demo_counts(c):
    """Row counts per table outside the demo site; apply must leave them unchanged."""
    return {t: c.execute(f"SELECT count(*) AS n FROM {t} t WHERE {_site_condition(t, False)}").fetchone()["n"] for t in TABLES}


def _affected(c):
    """Exact count, checksum over every id, and a bounded id sample per table the plan touches."""
    out = {}
    for table, condition in AFFECTED.items():
        key = ID_EXPR[table]
        head = c.execute(f"SELECT count(*) AS n, md5(coalesce(string_agg(k,',' ORDER BY k),'')) AS h "
                         f"FROM (SELECT {key} AS k FROM {table} t WHERE {condition}) q").fetchone()
        sample = [r["k"] for r in c.execute(f"SELECT {key} AS k FROM {table} t WHERE {condition} ORDER BY 1 LIMIT {ID_SAMPLE_MAX}")]
        out[table] = {"count": head["n"], "ids": sample, "ids_truncated": head["n"] > len(sample), "ids_sha256": head["h"]}
    return out


def _snapshot(c):
    """Hash large rows server-side; credential values never leave SQL."""
    fingerprints = {}
    for table in TABLES:
        expression = "to_jsonb(t)::text"
        if table == "meta_connections":
            expression = "((to_jsonb(t)-'token_encrypted') || jsonb_build_object('has_token',t.token_encrypted IS NOT NULL))::text"
        fingerprints[table] = c.execute(
            f"SELECT count(*) AS n, md5(coalesce(string_agg(row_hash,'' ORDER BY row_hash),'')) AS hash "
            f"FROM (SELECT md5({expression}) AS row_hash FROM {table} t WHERE {_site_condition(table)}) q").fetchone()
    # Protected sessions are found by query: every demo-site session that is not synthetic.
    real = list(c.execute("SELECT s.id, (SELECT count(*) FROM events e WHERE e.session_id=s.id) AS events FROM sessions s "
                          "WHERE s.site_id=%s AND NOT s.is_synthetic ORDER BY s.id", (SITE,)))
    synthetic = c.execute("SELECT count(*) n FROM sessions WHERE site_id=%s AND is_synthetic", (SITE,)).fetchone()["n"]
    meta = c.execute("SELECT c.source, c.token_encrypted IS NOT NULL AS has_token, a.id AS account_id, a.name AS account_name, "
                     "a.currency AS account_currency, a.timezone_name AS account_timezone FROM meta_connections c "
                     "LEFT JOIN meta_ad_accounts a ON a.site_id=c.site_id AND a.is_selected WHERE c.site_id=%s "
                     "ORDER BY a.id LIMIT 1", (SITE,)).fetchone()
    database = c.execute("SELECT current_database() AS database,inet_server_addr()::text AS host,inet_server_port() AS port").fetchone()
    return {"database": database, "fingerprints": fingerprints, "synthetic_sessions": synthetic,
            "preserved_real_sessions": [r["id"] for r in real],
            "protected_sessions": [{"id": r["id"], "events": r["events"]} for r in real], "meta": meta,
            "affected": _affected(c),
            "real_recordings": {r["id"]: _file_digest(DATA_DIR / "recordings" / r["id"]) for r in real},
            "templates": _file_digest(DATA_DIR / "templates")}


def _outside_collisions(c, data):
    """Generated ids that already exist outside the demo site: rows the plan would collide with (must be 0)."""
    ids, vids = [r[0] for r in data["sessions"]], list(data["visitors"])
    return (c.execute("SELECT count(*) AS n FROM sessions WHERE id=ANY(%s) AND site_id<>%s", (ids, SITE)).fetchone()["n"]
            + c.execute("SELECT count(*) AS n FROM visitors WHERE id=ANY(%s) AND site_id<>%s", (vids, SITE)).fetchone()["n"])


def preview(now=None, *, connection=None):
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    data = generate(now)
    if connection is None:
        with conn() as c, c.transaction():
            c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = _snapshot(c)
            outside = {"affected": _outside_collisions(c, data), "rows": outside_demo_counts(c)}
    else:
        snapshot = _snapshot(connection)
        outside = {"affected": _outside_collisions(connection, data), "rows": outside_demo_counts(connection)}
    meta = snapshot["meta"] or {}
    from .record import _load_templates
    templates = _load_templates()
    usable = sum(1 for values in templates.values() for value in values if list(value["dir"].glob("*.json.gz")))
    out = {"version": VERSION, "operation": "restore_demo", "site": SITE, "as_of": now.isoformat(),
           "generation_sha256": _digest(data),
           "snapshot": snapshot, "generate": {"sessions": len(data["sessions"]), "events": len(data["events"]),
                                               "visitors": len(data["visitors"]), "days": 28, "ads": 4},
           "preserve": {"real_sessions": snapshot["preserved_real_sessions"], "real_conversations": True,
                        "protected_sessions": snapshot["protected_sessions"]},
           "replace": {"synthetic_sessions": snapshot["synthetic_sessions"], "seed_findings_only": True,
                       "meta_connection": {"source": "sample", "name": "Lina Studio Reklam Hesabı", "currency": "TRY",
                                           "timezone": "Europe/Istanbul", "remove_real_token": bool(meta.get("has_token")),
                                           "clear_pending_oauth_states": True}},
           "meta_conversion": {"from": {"source": meta.get("source"), "account": meta.get("account_name"),
                                        "currency": meta.get("account_currency"), "timezone": meta.get("account_timezone")},
                               "to": {"source": "sample", "account": "Lina Studio Reklam Hesabı", "currency": "TRY",
                                      "timezone": "Europe/Istanbul"}},
           "other_sites": outside, "other_sites_affected": outside["affected"],
           "warnings": [] if usable else ["Recording templates missing; generate templates in an isolated rig before applying"]}
    out["manifest_sha256"] = _digest(out)
    return out


def _comparable(plan):
    """Live traffic on other sites may change between preview and apply; only the demo site must be unchanged
    (rows outside it are verified separately, inside the transaction)."""
    out = {k: v for k, v in plan.items() if k not in ("manifest_sha256", "other_sites")}
    return out


def remove_old_synthetic_files(ids, new_ids=()):
    root = (DATA_DIR / "recordings").resolve()
    for sid in set(ids) - set(new_ids):
        path = root / sid
        if not path.resolve().is_relative_to(root) or path.is_symlink():
            raise ValueError("Unsafe synthetic recording path")
        with conn() as c:
            if c.execute("SELECT 1 FROM sessions WHERE id=%s AND (site_id<>%s OR NOT is_synthetic)", (sid, SITE)).fetchone():
                raise ValueError("Recording belongs to protected data")
        shutil.rmtree(path, ignore_errors=True)


def apply_manifest(plan):
    expected = dict(plan)
    checksum = expected.pop("manifest_sha256", None)
    if checksum != _digest(expected) or plan.get("version") != VERSION or plan.get("site") != SITE or plan.get("operation") != "restore_demo":
        raise ValueError("Invalid reviewed seed manifest")
    as_of = datetime.fromisoformat(plan["as_of"])
    if as_of.date() != datetime.now(timezone.utc).date():
        raise ValueError("Seed manifest is from another day; review a fresh preview")
    if plan.get("warnings"):
        raise ValueError("Resolve seed preview warnings and review a fresh manifest")
    with conn() as c, c.transaction():
        lock_tables(c)
        current = preview(as_of, connection=c)
        if _comparable(current) != _comparable(plan):
            raise ValueError("Seed preview is stale; database, files or generator changed. Review a fresh preview")
        if current["other_sites_affected"] or plan["other_sites_affected"]:
            raise ValueError("Seed plan would touch rows outside the demo site; refusing")
        data = generate(as_of)
        before = outside_demo_counts(c)
        result = write_generated(data, c)
        after = outside_demo_counts(c)
        if before != after:
            raise ValueError("Seed apply changed rows outside the demo site; rolled back: "
                             + json.dumps({t: [before[t], after[t]] for t in before if before[t] != after[t]}))
    result["other_sites_affected"] = sum(abs(after[t] - before[t]) for t in after)
    result["other_sites_rows"] = {"before": before, "after": after}
    # Everything below runs after the commit. Order matters: new recordings are attached before the previous
    # synthetic folders are removed, so a failed attach never loses recordings that still exist on disk.
    old_ids = result.pop("old_synthetic_ids")
    new_ids = [r[0] for r in data["sessions"]]
    done = ["database restored and committed"]
    step = "recordings"
    try:
        from .record import attach
        result["recordings"] = attach(verbose=False)
        done.append("recordings attached")
        step = "sample findings"
        from .findings import seed_findings
        found = seed_findings(as_of)
        result["findings"], result["findings_warnings"] = found["created"], found["warnings"]
        done.append("sample findings created")
        step = "old recording files"
        remove_old_synthetic_files(old_ids, new_ids)
        done.append("old synthetic recording files removed")
        step = "frustration scores"
        from ..query.frustration import rescore_all
        result["scored"] = rescore_all(SITE)
        done.append("frustration scores computed")
        step = "visitor quality"
        from .history import train_history
        result["quality_history"] = train_history(as_of)   # weekly model history (sample-scenario.md)
        from ..query.quality import score_site
        result["quality"] = score_site(SITE)
        done.append("visitor quality scored and model trained")
    except Exception as exc:
        raise RuntimeError(
            f"Seed database changes are committed, but the step '{step}' failed: {exc}. Done: {'; '.join(done)}. "
            "Not done: the remaining post-commit steps. Re-running the preview and `--apply --plan <fresh plan>` is safe "
            "and idempotent (it replaces only synthetic demo data, re-attaches recordings and recreates sample findings); "
            "leftover recording folders of replaced sessions are unreferenced and harmless.") from exc
    result["warnings"] = result["findings_warnings"]
    return result
