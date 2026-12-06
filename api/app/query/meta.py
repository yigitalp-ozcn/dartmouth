"""Meta spend tree for the Kampanyalar page. Definitions: contracts/metrics.md, "Meta spend and cost"."""
from ..db import fetchall, fetchone
from ..meta.linkcheck import link_status
from ..meta.text import tr_lower
from .frustration import FRUSTRATED_MIN
from .quality import qualified_sql
from .core import Filters, goal_sql, low, primary_goal, ratio, today, where
from .insights import compute_losses, public, roll_up

METRIC_KEYS = ("spend", "impressions", "inline_link_clicks", "sessions", "goal_sessions", "frustrated_sessions",
               "scored_sessions", "quality_scored", "qualified_sessions", "quality_sum")


def cost_available(f: Filters) -> bool:
    """Filters Meta cannot split (device, browser, source, missing attribution) leave cost undefined."""
    return not (f.device or f.browser or f.source or f.missing)


def _empty(f: Filters, connected: bool, acct: dict | None = None) -> dict:
    return {"connected": connected, "currency": acct["currency"] if acct else None,
            "timezone_name": acct["timezone_name"] if acct else None, "cost_available": cost_available(f),
            "days": f.days, "partial_today": _partial(f, acct), "totals": None, "top_loss_ad": None, "campaigns": [],
            "weak": [], "unmatched": []}


def _partial(f: Filters, acct: dict | None) -> bool:
    """Meta days are account-local: the period is unfinished when its last day is the account's today."""
    if not acct:
        return False
    f = f.resolved()
    return f.cut is None and f.date_to == today(acct["timezone_name"], f.as_of)


def _div(a, b, nd):
    return round(a / b, nd) if b else None


def _derive(m: dict, cost_ok: bool) -> dict:
    m = dict(m)
    m["spend"] = round(m["spend"], 2)
    m["cvr"] = round(ratio(m["goal_sessions"], m["sessions"]), 4)
    m["click_to_site"] = _div(m["sessions"], m["inline_link_clicks"], 4) if cost_ok else None
    m["cost_per_session"] = _div(m["spend"], m["sessions"], 2) if cost_ok else None
    m["cost_per_goal"] = _div(m["spend"], m["goal_sessions"], 2) if cost_ok else None
    # frustrated / scored sessions (metrics.md, "Frustration score"); null when none is scored yet
    m["frustrated_share"] = _div(m.get("frustrated_sessions", 0), m.get("scored_sessions", 0), 4)
    # visitor quality (metrics.md, "Visitor quality score"): mean score and qualified share of the scored sessions
    m["avg_quality"] = _div(m.pop("quality_sum", 0.0), m.get("quality_scored", 0), 4)
    m["qualified_share"] = _div(m.get("qualified_sessions", 0), m.get("quality_scored", 0), 4)
    m["low_data"] = low(m["sessions"])  # matched sessions only; independent of loss_status
    return m


def _zero() -> dict:
    return {"spend": 0.0, "impressions": 0, "inline_link_clicks": 0, "sessions": 0, "goal_sessions": 0,
            "frustrated_sessions": 0, "scored_sessions": 0, "quality_scored": 0, "qualified_sessions": 0, "quality_sum": 0.0}


def _add(into: dict, m: dict) -> None:
    for k in METRIC_KEYS:
        into[k] += m[k]


PREV_KEYS = ("spend", "sessions", "goal_sessions", "cvr", "lost_money")


def _nodes(out: dict):
    """(key, node) for every node of a tree response; keys match across periods."""
    if out.get("totals") is not None:
        yield ("t",), out["totals"]
    for c in out["campaigns"]:
        yield ("c", c["id"]), c
        for s in c["adsets"]:
            yield ("s", c["id"], s["id"]), s
            for a in s["ads"]:
                yield ("a", a["id"]), a


def meta_campaigns(f: Filters, compare: str | None = None) -> dict:
    """The Meta tree; with compare='previous' every node also gets `prev` (metrics.md, "Lost money")."""
    if compare not in (None, "", "none", "previous"):
        raise ValueError("compare must be previous")
    out = _tree(f)
    if compare == "previous":
        prev = {k: n for k, n in _nodes(_tree(f.resolved().prev()))}
        for k, n in _nodes(out):
            p = prev.get(k)
            n["prev"] = ({key: p.get(key) for key in PREV_KEYS} if p else
                         {"spend": 0.0, "sessions": 0, "goal_sessions": 0, "cvr": 0.0, "lost_money": None})
    return out


def _tree(f: Filters) -> dict:
    f = f.resolved()
    conn_row = fetchone("SELECT source, token_encrypted, disconnected_at FROM meta_connections WHERE site_id=%(s)s",
                        {"s": f.site})
    connected = bool(conn_row and conn_row["disconnected_at"] is None
                     and (conn_row["source"] == "sample" or conn_row["token_encrypted"] is not None))
    acct = fetchone("SELECT * FROM meta_ad_accounts WHERE site_id=%(s)s AND is_selected", {"s": f.site})
    if not acct:
        return _empty(f, connected)
    site, aid = f.site, acct["id"]
    camps = fetchall("SELECT id,name,effective_status FROM meta_campaigns WHERE site_id=%(s)s AND account_id=%(a)s",
                     {"s": site, "a": aid})
    if not camps and not fetchone("SELECT 1 FROM meta_ads WHERE site_id=%(s)s AND account_id=%(a)s LIMIT 1",
                                  {"s": site, "a": aid}):
        return _empty(f, connected, acct)
    adsets = fetchall("SELECT id,name,campaign_id,effective_status FROM meta_adsets WHERE site_id=%(s)s "
                      "AND account_id=%(a)s", {"s": site, "a": aid})
    ads = fetchall("SELECT id,name,campaign_id,adset_id,effective_status,thumbnail_url,image_url,url_tags,link_url "
                   "FROM meta_ads WHERE site_id=%(s)s AND account_id=%(a)s", {"s": site, "a": aid})
    ad_by_id = {a["id"]: a for a in ads}

    cost_ok = cost_available(f)
    camp_filter = tr_lower(f.utm_campaign) if f.utm_campaign else None

    # ---- sessions per ad (matched by ad_id), weak (utm_campaign only) and unmatched ad ids ----
    goal = primary_goal(site, f.goal_id)
    params: dict = {}
    w = where(f, params)
    match = goal_sql(goal, params)
    # Every session matched to an ad in the period: the ad and campaign filters only choose the visible rows,
    # so the lost-money comparison group stays the whole account (metrics.md, "Lost money").
    ad_params: dict = {}
    ad_w = where(f, ad_params, skip=("ad_id", "utm_campaign"))
    ad_match = goal_sql(goal, ad_params)
    per_ad = fetchall(f"SELECT NULLIF(s.ad_id,'') AS ad, count(*) AS sessions, "
                      f"count(*) FILTER (WHERE {ad_match}) AS goals, count(s.frustration_score) AS scored, "
                      f"count(*) FILTER (WHERE s.frustration_score >= {FRUSTRATED_MIN}) AS frustrated, "
                      f"count(s.quality_score) AS q_scored, count(*) FILTER (WHERE {qualified_sql('s')}) AS q_ok, "
                      f"coalesce(sum(s.quality_score), 0) AS q_sum FROM sessions s "
                      f"WHERE {ad_w} AND NULLIF(s.ad_id,'') IS NOT NULL GROUP BY 1", ad_params)
    weak_rows = fetchall(f"SELECT tr_lower(s.utm_campaign) AS k, count(*) AS sessions, "
                         f"count(*) FILTER (WHERE {match}) AS goals FROM sessions s WHERE {w} "
                         f"AND NULLIF(s.ad_id,'') IS NULL AND NULLIF(btrim(s.utm_campaign),'') IS NOT NULL GROUP BY 1",
                         params)

    # ---- spend per ad, account-local days ----
    spend = {r["ad_id"]: r for r in fetchall(
        "SELECT i.ad_id, sum(i.spend) AS spend, sum(i.impressions) AS impressions, "
        "sum(i.inline_link_clicks) AS ilc FROM meta_insights_daily i "
        "JOIN meta_ads a ON a.site_id=i.site_id AND a.id=i.ad_id AND a.account_id=%(a)s "
        "WHERE i.site_id=%(s)s AND i.date BETWEEN %(d0)s AND %(d1)s GROUP BY 1",
        {"s": site, "a": aid, "d0": f.date_from, "d1": f.date_to})}

    def visible_campaign(cid) -> bool:
        if camp_filter is None:
            return True
        c = next((c for c in camps if c["id"] == cid), None)
        return bool(c and tr_lower(c["name"]) == camp_filter)

    all_ads: dict[str, dict] = {}
    for a in ads:
        s = spend.get(a["id"])
        all_ads[a["id"]] = {"spend": float(s["spend"]) if s else 0.0, "impressions": int(s["impressions"]) if s else 0,
                            "inline_link_clicks": int(s["ilc"]) if s else 0, "sessions": 0, "goal_sessions": 0,
                            "frustrated_sessions": 0, "scored_sessions": 0, "quality_scored": 0,
                            "qualified_sessions": 0, "quality_sum": 0.0}
    unmatched = []
    for r in per_ad:
        if r["ad"] in all_ads:
            all_ads[r["ad"]]["sessions"] += r["sessions"]
            all_ads[r["ad"]]["goal_sessions"] += r["goals"]
            all_ads[r["ad"]]["frustrated_sessions"] += r["frustrated"]
            all_ads[r["ad"]]["scored_sessions"] += r["scored"]
            all_ads[r["ad"]]["quality_scored"] += r["q_scored"]
            all_ads[r["ad"]]["qualified_sessions"] += r["q_ok"]
            all_ads[r["ad"]]["quality_sum"] += float(r["q_sum"])
        elif not f.ad_id or r["ad"] == f.ad_id:
            unmatched.append({"ad_id": r["ad"], "sessions": r["sessions"], "goal_sessions": r["goals"],
                              "cvr": round(ratio(r["goals"], r["sessions"]), 4), "low_data": low(r["sessions"])})
    unmatched.sort(key=lambda u: (-u["sessions"], u["ad_id"]))
    losses = compute_losses([{"id": k, **m} for k, m in all_ads.items()], f.days, cost_ok)
    ad_metrics = {k: m for k, m in all_ads.items()
                  if (not f.ad_id or k == f.ad_id) and visible_campaign(ad_by_id[k]["campaign_id"])}

    # ---- tree: campaign > ad set > ad (ad set / campaign taken from the ad) ----
    camp_by_id = {c["id"]: c for c in camps}
    set_by_id = {s["id"]: s for s in adsets}
    tree: dict[str, dict] = {}
    totals = _zero()
    all_loss: list[dict] = []
    for ad_id, m in ad_metrics.items():
        a = ad_by_id[ad_id]
        active = a["effective_status"] == "ACTIVE"
        if not (m["spend"] or m["sessions"] or m["impressions"] or active):
            continue
        cid, sid = a["campaign_id"] or "", a["adset_id"] or ""
        c = camp_by_id.get(cid, {})
        cnode = tree.setdefault(cid, {"id": cid or None, "name": c.get("name"), "status": c.get("effective_status"),
                                      **_zero(), "_sets": {}, "_loss": []})
        s = set_by_id.get(sid, {})
        snode = cnode["_sets"].setdefault(sid, {"id": sid or None, "name": s.get("name"),
                                                "status": s.get("effective_status"), **_zero(), "ads": [], "_loss": []})
        snode["ads"].append({"id": ad_id, "name": a["name"], "status": a["effective_status"],
                             "thumbnail_url": a["thumbnail_url"] or a["image_url"],
                             "link_status": link_status(a["url_tags"], a["link_url"], ad_id), **_derive(m, cost_ok),
                             **public(losses[ad_id])})
        snode["_loss"].append(losses[ad_id])
        cnode["_loss"].append(losses[ad_id])
        all_loss.append(losses[ad_id])
        _add(snode, m)
        _add(cnode, m)
        _add(totals, m)

    def order(n):
        return (-n["spend"], -n["sessions"], n.get("name") or n.get("id") or "")

    campaigns = []
    for cnode in sorted(tree.values(), key=order):
        sets = []
        for snode in sorted(cnode.pop("_sets").values(), key=order):
            ads_out = sorted(snode.pop("ads"), key=order)
            sets.append({**_derive(snode, cost_ok), **roll_up(snode.pop("_loss"), cost_ok), "ads": ads_out})
        campaigns.append({**_derive(cnode, cost_ok), **roll_up(cnode.pop("_loss"), cost_ok), "adsets": sets})
    top = max((a for c in campaigns for s in c["adsets"] for a in s["ads"] if a["lost_money"]),
              key=lambda a: a["lost_money"], default=None)

    # ---- weak matches: utm_campaign == campaign name (Turkish-aware), never costed ----
    by_name: dict[str, dict] = {}
    for c in camps:
        if c["name"] and visible_campaign(c["id"]):
            by_name.setdefault(tr_lower(c["name"]), c)
    weak = []
    for r in weak_rows:
        c = by_name.get(r["k"])
        if c:
            weak.append({"campaign_name": c["name"], "campaign_id": c["id"], "sessions": r["sessions"],
                         "goal_sessions": r["goals"], "cvr": round(ratio(r["goals"], r["sessions"]), 4),
                         "low_data": low(r["sessions"])})
    weak.sort(key=lambda x: -x["sessions"])

    return {"connected": connected, "currency": acct["currency"], "timezone_name": acct["timezone_name"],
            "cost_available": cost_ok, "days": f.days, "partial_today": _partial(f, acct),
            "totals": {**_derive(totals, cost_ok), **roll_up(all_loss, cost_ok)},
            "top_loss_ad": {"id": top["id"], "name": top["name"], "lost_money": top["lost_money"]} if top else None,
            "campaigns": campaigns,
            "weak": weak, "unmatched": unmatched}
