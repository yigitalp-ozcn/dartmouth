"""Onboarding steps on a site row: analyze (crawl + profile, saved on the site) and confirm (name, purpose,
primary goal from the suggestion when the site has none)."""
import json

import httpx

from .. import query as q
from ..db import fetchone
from . import crawl as C, profile as P


def analyze(site_id: str) -> dict | None:
    """Crawl the site's URL (or https://domain), save and return the profile. None for an unknown site.
    A start page that cannot be read gives a profile with `error` set; the owner fills it by hand."""
    r = fetchone("SELECT id, name, domain, url FROM sites WHERE id=%(i)s", {"i": site_id})
    if not r:
        return None
    url = r["url"] or f"https://{r['domain']}"
    try:
        prof = P.build_profile(C.crawl(url), r["domain"])
    except C.CrawlError as e:
        prof = P.failed_profile(r["domain"], e.code)
    except httpx.HTTPError as e:
        prof = P.failed_profile(r["domain"], "timeout" if isinstance(e, httpx.TimeoutException) else "unreachable")
    rename = prof["name"] and r["name"] == r["domain"]  # still the host the site was created with
    fetchone("UPDATE sites SET profile=%(p)s::jsonb" + (", name=%(n)s" if rename else "") + " WHERE id=%(i)s RETURNING id",
             {"p": json.dumps(prof, ensure_ascii=False), "n": (prof["name"] or "")[:120], "i": site_id})
    return prof


def confirm(site_id: str, name: str | None = None, purpose: str | None = None) -> dict | None:
    """The owner accepted the card: store edits and create the suggested primary goal if the site has no goal."""
    site = q.update_site(site_id, name=name, purpose=purpose)
    if site is None:
        return None
    prof = site.get("profile") or {}
    goal = None
    if not q.list_goals(site_id):
        nm, kind, match = P.GOALS.get(prof.get("suggested_goal"), P.GOALS["form_submit"])
        goal = q.create_goal(site_id, nm, kind, match, is_primary=True)
    return {"site": q.get_site(site_id), "goal": goal}
