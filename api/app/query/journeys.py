"""Channel journey (metrics.md, "Channel journey"): first touch → last touch → outcome, per visitor."""
from ..db import fetchall
from .core import Filters, goal_sql, low, primary_goal, where

LEVELS = ("source", "campaign", "ad")
SOURCE_LABELS = {"meta": "Meta", "google": "Google araması", "organic_social": "Organik sosyal", "referral": "Yönlendiren site",
                 "direct": "Doğrudan", "email": "E-posta"}
OUTCOMES = {"converted": "Dönüştü", "not_converted": "Henüz dönüşmedi"}
OTHER_SHARE = 0.03
OTHER = "__other__"


def _visitors(f: Filters) -> list[dict]:
    """One row per visitor with a countable session in the period: first touch, last touch, converted.
    Device and ad filters do not apply (the journey crosses sessions)."""
    f = Filters(site=f.site, date_from=f.date_from, date_to=f.date_to, goal_id=f.goal_id, tz=f.tz, now=f.now).resolved()
    params: dict = {}
    goal = primary_goal(f.site, f.goal_id)
    w = where(f, params)
    g = goal_sql(goal, params)
    return fetchall(
        f"WITH ps AS (SELECT s.id, s.visitor_id, s.started_at, s.source, NULLIF(s.ad_id,'') AS ad_id, ({g}) AS g "
        f"FROM sessions s WHERE {w}), "
        "v AS (SELECT visitor_id, bool_or(g) AS conv, "
        "(array_agg(source ORDER BY started_at, id) FILTER (WHERE g))[1] AS g_src, "
        "(array_agg(ad_id ORDER BY started_at, id) FILTER (WHERE g))[1] AS g_ad, "
        "(array_agg(source ORDER BY started_at DESC, id DESC))[1] AS l_src, "
        "(array_agg(ad_id ORDER BY started_at DESC, id DESC))[1] AS l_ad FROM ps GROUP BY visitor_id) "
        "SELECT v.visitor_id, v.conv, CASE WHEN v.conv THEN v.g_src ELSE v.l_src END AS last_src, "
        "CASE WHEN v.conv THEN v.g_ad ELSE v.l_ad END AS last_ad, vi.first_source, NULLIF(vi.first_ad_id,'') AS first_ad "
        "FROM v LEFT JOIN visitors vi ON vi.id=v.visitor_id AND vi.site_id=%(site)s ORDER BY v.visitor_id", params)


def _namer(site: str, level: str):
    ads = {r["id"]: r for r in fetchall(
        "SELECT a.id, a.name, a.campaign_id, c.name AS campaign FROM meta_ads a "
        "LEFT JOIN meta_campaigns c ON c.site_id=a.site_id AND c.id=a.campaign_id WHERE a.site_id=%(s)s", {"s": site})}

    def touch(source: str | None, ad: str | None) -> tuple[str, str]:
        if level != "source" and ad:
            a = ads.get(ad)
            if level == "ad":
                return f"ad:{ad}", (a["name"] if a and a["name"] else ad)
            if a and a["campaign_id"]:
                return f"campaign:{a['campaign_id']}", a["campaign"] or a["campaign_id"]
            return f"ad:{ad}", ad
        src = source or ("meta" if ad else "direct")
        if level != "source" and src == "meta":
            return "meta", "Meta (reklam bilinmiyor)"
        return src, SOURCE_LABELS.get(src, src)
    return touch


def _paths(f: Filters, level: str) -> tuple[list[dict], dict, dict]:
    """Per visitor: (first node id, last node id, outcome node id), after merging small channels into Diğer."""
    if level not in LEVELS:
        raise ValueError("level must be source|campaign|ad")
    touch = _namer(f.site, level)
    labels: dict[str, str] = {}
    out = []
    for r in _visitors(f):
        fk, fl = touch(r["first_source"], r["first_ad"])
        lk, ll = touch(r["last_src"], r["last_ad"])
        labels[f"first:{fk}"], labels[f"last:{lk}"] = fl, ll
        out.append({"visitor_id": r["visitor_id"], "first": f"first:{fk}", "last": f"last:{lk}",
                    "outcome": "outcome:" + ("converted" if r["conv"] else "not_converted")})
    members: dict[str, list[str]] = {}
    for col in ("first", "last"):
        counts: dict[str, int] = {}
        for p in out:
            counts[p[col]] = counts.get(p[col], 0) + 1
        small = sorted(k for k, n in counts.items() if n < OTHER_SHARE * len(out))
        if len(small) < 2:
            continue
        oid = f"{col}:{OTHER}"
        members[oid] = [k.split(":", 1)[1] for k in small]
        labels[oid] = f"Diğer ({len(small)})"
        s = set(small)
        for p in out:
            if p[col] in s:
                p[col] = oid
    return out, labels, members


def channels(f: Filters, level: str = "source") -> dict:
    f = f.resolved()
    paths, labels, members = _paths(f, level)
    goal = primary_goal(f.site, f.goal_id)
    nodes: dict[str, dict] = {}
    links: dict[tuple[str, str], int] = {}
    for p in paths:
        conv = p["outcome"] == "outcome:converted"
        for col, key in enumerate((p["first"], p["last"], p["outcome"])):
            n = nodes.setdefault(key, {"id": key, "label": labels.get(key) or OUTCOMES[key.split(":", 1)[1]], "column": col,
                                       "visitors": 0, "conversions": 0})
            n["visitors"] += 1
            n["conversions"] += conv
        for a, b in ((p["first"], p["last"]), (p["last"], p["outcome"])):
            links[(a, b)] = links.get((a, b), 0) + 1
    for n in nodes.values():
        n["rate"] = round(n["conversions"] / n["visitors"], 4) if n["visitors"] else None
        n["low_data"] = low(n["visitors"])
        if n["id"] in members:
            n["members"] = members[n["id"]]
    order = sorted(nodes.values(), key=lambda n: (n["column"], n["id"].endswith(OTHER), -n["visitors"], n["id"]))
    return {"level": level, "goal": {"id": goal["id"], "name": goal["name"]} if goal else None,
            "total_visitors": len(paths), "converted": sum(p["outcome"] == "outcome:converted" for p in paths),
            "nodes": order,
            "links": [{"source": a, "target": b, "visitors": n} for (a, b), n in
                      sorted(links.items(), key=lambda x: (-x[1], x[0]))]}


def journey_visitors(f: Filters, level: str, node: str) -> list[str]:
    """The visitors behind one node of `channels` (Oturumlar opened from Yolculuk)."""
    col = node.split(":", 1)[0]
    if col not in ("first", "last", "outcome"):
        raise ValueError("unknown journey node")
    paths, _, _ = _paths(f.resolved(), level)
    return [p["visitor_id"] for p in paths if p[col] == node]
