"""Accounts and site ownership (api.md, "Site isolation"). Sites created before accounts have no owner: only the
admin (PANEL_PASSWORD) sees them until they are claimed here. Preview by default; --apply writes.

  uv run python -m app.maintenance.users                                   # accounts and their sites, unowned sites
  uv run python -m app.maintenance.users --claim you@shop.com --site s1a2b3c4
  uv run python -m app.maintenance.users --claim you@shop.com --all-unowned --apply
"""
import argparse
import json

from ..db import conn, fetchall, fetchone


def overview() -> dict:
    users = fetchall("SELECT u.id, u.email, u.name, u.created_at::text AS created_at, "
                     "COALESCE(array_agg(s.id) FILTER (WHERE s.id IS NOT NULL), '{}') AS sites "
                     "FROM users u LEFT JOIN sites s ON s.owner_user_id=u.id GROUP BY u.id ORDER BY u.id")
    unowned = [r["id"] for r in fetchall("SELECT id FROM sites WHERE owner_user_id IS NULL AND NOT is_sample "
                                         "ORDER BY created_at")]
    return {"users": users, "unowned_sites": unowned}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--claim", metavar="EMAIL", help="account that receives the sites")
    parser.add_argument("--site", nargs="+", default=[], metavar="SITE_ID", help="site ids to hand over")
    parser.add_argument("--all-unowned", action="store_true", help="every site without an owner (samples excluded)")
    parser.add_argument("--apply", action="store_true", help="really write (default: preview only)")
    args = parser.parse_args()
    info = overview()
    if not args.claim:
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return
    user = fetchone("SELECT id, email FROM users WHERE email=%(e)s", {"e": args.claim.strip().lower()})
    if not user:
        raise SystemExit(f"no account with e-mail {args.claim}")
    ids = list(dict.fromkeys(args.site + (info["unowned_sites"] if args.all_unowned else [])))
    if not ids:
        raise SystemExit("name sites with --site or use --all-unowned")
    known = {r["id"] for r in fetchall("SELECT id FROM sites WHERE id = ANY(%(i)s)", {"i": ids})}
    unknown = [s for s in ids if s not in known]
    if unknown:
        raise SystemExit(f"unknown site(s): {', '.join(unknown)}")
    if not args.apply:
        print(json.dumps({"preview": {"to": user["email"], "sites": ids}, "note": "nothing written; re-run with --apply"},
                         ensure_ascii=False, indent=2))
        return
    with conn() as c:
        c.execute("UPDATE sites SET owner_user_id=%(u)s WHERE id = ANY(%(i)s)", {"u": user["id"], "i": ids})
    print(json.dumps({"claimed": {"to": user["email"], "sites": ids}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
