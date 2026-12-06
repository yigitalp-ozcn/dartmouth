"""Demo account (api.md, "Accounts"; DEPLOY.md, "Demo hesabı"): one account that owns the sample site `demo`, so a
presentation logs in with e-mail and password and sees every screen filled with the sample scenario
(contracts/sample-scenario.md, 90 days with a dated history: the losing video ad, measurement audit, funnel drop, frustration, errors, visitor
quality, Meta Pixel and CAPI previews). Preview by default; --apply writes.

  python -m app.maintenance.demo_account --email demo@gmail.com --password demo            # preview
  python -m app.maintenance.demo_account --email demo@gmail.com --password demo --apply    # write

--apply: creates the `demo` sample site when missing, refreshes its synthetic data (--seed auto: only when it has no
synthetic sessions or the newest one is older than a day, so the dates follow today; always / never), creates the
account or resets its password, and makes it the site's owner. The site stays a sample (`is_sample`): it never calls
Meta and stays read-only for every other account. The password is set here, not through signup, so the signup
minimum length does not apply. E-mail and password may also come from DEMO_ACCOUNT_EMAIL / DEMO_ACCOUNT_PASSWORD.
"""
import argparse
import json
import os
from datetime import datetime, timedelta, timezone

from ..auth import hash_password
from ..db import conn, fetchone, init_schema

SITE = "demo"
STALE = timedelta(days=1)


def state(email: str) -> dict:
    site = fetchone("SELECT id, name, is_sample, owner_user_id FROM sites WHERE id=%(s)s", {"s": SITE})
    synthetic = fetchone("SELECT count(*) AS n, max(started_at) AS newest FROM sessions WHERE site_id=%(s)s AND is_synthetic",
                         {"s": SITE})
    user = fetchone("SELECT id, email FROM users WHERE email=%(e)s", {"e": email})
    return {"site": site, "synthetic_sessions": synthetic["n"],
            "newest_synthetic": synthetic["newest"].isoformat() if synthetic["newest"] else None, "user": user}


def needs_seed(st: dict, mode: str, now: datetime | None = None) -> bool:
    if mode == "always":
        return True
    if mode == "never":
        return False
    if not st["synthetic_sessions"] or not st["newest_synthetic"]:
        return True
    now = now or datetime.now(timezone.utc)
    return now - datetime.fromisoformat(st["newest_synthetic"]) > STALE


def apply(email: str, password: str, seed: str = "auto") -> dict:
    from ..query.admin import ensure_demo_site
    init_schema()
    ensure_demo_site()
    out: dict = {"seeded": None}
    if needs_seed(state(email), seed):
        from ..seed import gen
        r = gen.run(verbose=False)
        out["seeded"] = {k: r[k] for k in ("sessions", "events", "visitors") if k in r}
        out["seeded"]["recordings"] = r.get("recordings")
    with conn() as c, c.transaction():
        row = c.execute("INSERT INTO users (email, name, password_hash) VALUES (%(e)s, 'Demo', %(h)s) "
                        "ON CONFLICT (email) DO UPDATE SET password_hash=EXCLUDED.password_hash RETURNING id",
                        {"e": email, "h": hash_password(password)}).fetchone()
        c.execute("UPDATE sites SET owner_user_id=%(u)s, is_sample=true WHERE id=%(s)s", {"u": row["id"], "s": SITE})
    out["account"] = {"email": email, "id": row["id"], "owns": SITE}
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", default=os.getenv("DEMO_ACCOUNT_EMAIL", ""))
    parser.add_argument("--password", default=os.getenv("DEMO_ACCOUNT_PASSWORD", ""))
    parser.add_argument("--seed", choices=("auto", "always", "never"), default="auto")
    parser.add_argument("--apply", action="store_true", help="really write (default: preview only)")
    args = parser.parse_args(argv)
    email = args.email.strip().lower()
    if "@" not in email or not args.password:
        parser.error("--email and --password (or DEMO_ACCOUNT_EMAIL / DEMO_ACCOUNT_PASSWORD) are required")
    if not args.apply:
        st = state(email)
        print(json.dumps({"preview": st, "would_seed": needs_seed(st, args.seed),
                          "note": "nothing written; re-run with --apply"}, ensure_ascii=False, indent=2, default=str))
        return
    print(json.dumps(apply(email, args.password, args.seed), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
