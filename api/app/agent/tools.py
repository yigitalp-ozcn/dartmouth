"""Agent tools: Python functions over the single query layer (app.query), exposed to the LangChain agent.
Outputs are compact (rounded, truncated). Numbers shown to users come only from here, never from the model."""
import json
import re
from datetime import date

from .. import query as q
from . import redact
from ..db import fetchall
from ..query.core import where
from ..query.core import LOW_DATA_MIN

MAX_ROWS = 8
NO_DATA = "İnceleme için en az 30 oturumu ve harcaması olan bir reklam gerekiyor."
STATUS_TEXT = {  # same meaning as INSIGHTS.status in web/lib/copy.ts
    "no_spend": "bu dönemde harcaması yok",
    "no_baseline": "karşılaştırılacak diğer reklamlarda yeterli veri yok",
    "low_data": f"henüz yeterli oturum yok (en az {LOW_DATA_MIN} gerekir)",
}
CURRENCY_SIGN = {"TRY": "₺", "USD": "$", "EUR": "€", "GBP": "£"}


def money(x, currency: str | None) -> str:
    """₺6.548 style (no decimals, dot thousands). Numbers stay numbers_ok-compatible."""
    v = f"{round(x or 0):,}".replace(",", ".")
    sign = CURRENCY_SIGN.get(currency or "")
    return f"{sign}{v}" if sign else (f"{v} {currency}" if currency else v)


# ---------------------------------------------------------------- the agent's only ad data source
def ad_table(base: q.Filters) -> tuple[list[dict], float]:
    """Ad rows for the agent, built from the Meta tree (meta_* tables). Loss fields come from compute_losses via
    q.meta_campaigns, so the agent always says exactly what Kampanyalar shows. Sorted by lost_money desc.
    worst_step = the funnel step where the ad trails the OTHER ads most (leave-one-out, as before)."""
    f = base.resolved().with_(ad_id=None)
    tree = q.meta_campaigns(f)
    cur = tree.get("currency")
    flat = [(c, a) for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"]]
    steps = q.get_steps(f.site)
    fn = q.funnel(f, "ad") if steps else {"breakdown": []}
    cnt = {b["key"]: [s["count"] for s in b["steps"]] for b in fn["breakdown"] if b["key"]}
    tot = [sum(v[i] for v in cnt.values()) for i in range(len(steps))]
    p: dict = {}
    mob = {r["ad_id"]: r for r in fetchall(
        f"SELECT s.ad_id, count(*) n, count(*) FILTER (WHERE s.device='mobile') m FROM sessions s "
        f"WHERE {where(f, p)} AND s.ad_id IS NOT NULL GROUP BY 1", p)}

    def rate(c, i):
        return c[i] / c[i - 1] if c[i - 1] else 0.0

    rows = []
    for c, a in flat:
        n, g = a["sessions"], a["goal_sessions"]
        worst = None
        mine = cnt.get(a["id"])
        if mine and mine[0]:
            other = [t - m for t, m in zip(tot, mine)]
            ref = other if other[0] >= LOW_DATA_MIN else tot
            best = None
            for i in range(1, len(steps)):
                gap = rate(mine, i) - rate(ref, i)
                if gap < 0 and (best is None or gap < best[0]):
                    best = (gap, i)
            if best:
                i = best[1]
                worst = {"key": steps[i]["key"], "name": steps[i]["name"], "rate": round(rate(mine, i), 4),
                         "benchmark_rate": round(rate(ref, i), 4)}
        m = mob.get(a["id"])
        rows.append({"ad_id": a["id"], "name": a["name"] or a["id"], "campaign_name": c.get("name"),
                     "spend": a["spend"] or 0.0, "sessions": n, "goal_sessions": g, "cvr": round(g / n, 4) if n else 0.0,
                     "lost_money": a["lost_money"], "lost_per_day": a["lost_per_day"],
                     "loss_status": a["loss_status"], "low_data": n < LOW_DATA_MIN, "worst_step": worst,
                     "mobile_share": round(m["m"] / m["n"], 4) if m and m["n"] else 0.0, "currency": cur})
    rows.sort(key=lambda r: (r["lost_money"] is None, -(r["lost_money"] or 0), -r["spend"]))
    ts = sum(r["sessions"] for r in rows)
    bench = sum(r["goal_sessions"] for r in rows) / ts if ts else 0.0
    if base.ad_id:
        rows = [r for r in rows if r["ad_id"] == base.ad_id]
    return rows, round(bench, 4)


def ad_names(site: str) -> dict[str, str]:
    return {r["id"]: r["name"] for r in fetchall("SELECT id, name FROM meta_ads WHERE site_id=%s", (site,))}

# ---------------------------------------------------------------- vocabulary
EVENT_NOUN = {  # noun phrase for "rate of ..."
    "add_to_cart": "sepete ekleme", "begin_checkout": "ödemeye geçme", "purchase": "satın alma",
    "add_payment_info": "ödeme bilgisi girme", "view_item": "ürün görüntüleme", "size_chart_open": "beden tablosu açma",
    "form_submit": "form gönderme", "form_start": "forma başlama",
}
COND_PARTICIPLE = {
    "size_chart_open": "beden tablosunu açan", "begin_checkout": "ödemeye geçen", "add_to_cart": "sepete ekleyen",
    "view_item": "ürünü görüntüleyen", "form_start": "forma başlayan", "add_payment_info": "ödeme bilgisi giren",
    "rage_click": "aynı yere art arda tıklayan", "js_error": "JavaScript hatası alan",
}
DEVICE_ADV = {"mobile": "mobilde", "desktop": "masaüstünde", "tablet": "tablette"}
GRAMMAR_COND = ("after_event", "has_event", "has_rage_click", "has_error", "page_prefix", "has_signal")
SIGNAL_PARTICIPLE = {   # metrics.md, "Frustration score"
    "rage_click": "art arda tıklayan", "dead_click": "tepki vermeyen öğeye tıklayan", "js_error": "JavaScript hatası alan",
    "api_error": "API hatası alan", "slow_load": "yavaş yüklenen sayfa gören", "button_retry": "butona tekrar tekrar tıklayan",
    "field_retry": "form alanına tekrar tekrar tıklayan", "page_loop": "iki sayfa arasında gidip gelen",
    "quick_skim": "sayfaları hızla geçen", "low_activity": "uzun süre etkileşimsiz kalan",
}


# ---------------------------------------------------------------- helpers
def base_filters(site: str, date_from=None, date_to=None, **kw) -> q.Filters:
    def d(x):
        return date.fromisoformat(x) if isinstance(x, str) and x else x
    kw = {k: v for k, v in kw.items() if v is not None}
    if "missing" in kw:
        kw["missing"] = tuple(kw["missing"])
    return q.Filters(site=site, date_from=d(date_from), date_to=d(date_to), **kw).resolved()


FILTER_KEYS = ("ad_id", "device", "source", "browser", "utm_campaign", "missing", "goal_id")


def context_defaults(flt: dict) -> dict:
    """Screen-context filters -> the tools' default filters (agent.md, "Screen context")."""
    out = {k: flt.get(k) for k in ("ad_id", "device", "source", "browser", "utm_campaign") if flt.get(k)}
    if flt.get("missing"):
        out["missing"] = tuple(flt["missing"])
    if flt.get("goal") is not None:
        out["goal_id"] = int(flt["goal"])
    return out


def low_note(n: int, prev: int | None = None) -> str:
    """The sentence a low-data result carries; the agent must repeat it instead of guessing a cause."""
    tail = f" (önceki dönemde {prev})" if prev is not None else ""
    return (f"Az veri: bu seçimde yalnızca {n} oturum var{tail}. Güvenilir bir neden söylenemez; bunu kullanıcıya "
            f"açıkça söyle ve tahmin yürütme.")


def event_types(site: str, date_from=None, date_to=None) -> set[str]:
    return {e["type"] for e in q.events_catalogue(base_filters(site, date_from, date_to))}


def pct(x) -> int:
    return round(float(x) * 100)


def validate_rule(rule: dict, types: set[str]) -> dict:
    """Normalise + validate a rule against the metrics.md grammar and existing event types. Raises ValueError."""
    if not isinstance(rule, dict):
        raise ValueError("rule must be an object")
    cohort = {k: v for k, v in (rule.get("cohort") or {}).items() if k in q.cohort.COHORT_KEYS and v}
    cond_in = rule.get("condition") or {}
    cond = {}
    for k, v in cond_in.items():
        if k not in GRAMMAR_COND:
            raise ValueError(f"unknown condition key {k}")
        if k in ("has_rage_click", "has_error"):
            if v:
                cond[k] = True
        elif k == "has_signal":
            if v not in q.frustration.SIGNALS:
                raise ValueError(f"unknown signal {v}")
            cond[k] = v
        elif k == "page_prefix":
            if not isinstance(v, str) or not v.startswith("/"):
                raise ValueError("page_prefix must start with /")
            cond[k] = redact.unmask_prefix(v)  # a masked path copied from tool output -> its prefix
        else:
            if v not in types:
                raise ValueError(f"unknown event type {v}")
            cond[k] = v
    oc_in = rule.get("outcome") or {}
    if len(oc_in) != 1:
        raise ValueError("outcome needs exactly one of event | not_event | exit_within_s")
    (ok, ov), = oc_in.items()
    if ok in ("event", "not_event"):
        if ov not in types:
            raise ValueError(f"unknown event type {ov}")
        oc = {ok: ov}
    elif ok == "exit_within_s":
        oc = {ok: max(1, min(int(ov), 600))}
    else:
        raise ValueError(f"unknown outcome {ok}")
    return {"cohort": cohort, "condition": cond, "outcome": oc}


def rule_key(rule: dict) -> str:
    return json.dumps({k: rule.get(k) or {} for k in ("cohort", "condition", "outcome")}, sort_keys=True)


def group_b(rule: dict, base: q.Filters) -> q.Filters:
    c = rule.get("cohort", {})
    kw = {}
    if c.get("device"):
        kw["device"] = c["device"]
    if c.get("ad_id"):
        kw["exclude_ad_id"] = c["ad_id"]
    elif c.get("browser"):
        kw["exclude_browser"] = c["browser"]
    return base.with_(**kw)


def rule_b_for(rule: dict) -> dict | None:
    pp = rule.get("condition", {}).get("page_prefix")
    if not pp:
        return None
    m = re.match(r"(/[^/]*/)", pp)  # compare against the whole section (e.g. /products/)
    return dict(rule, condition=dict(rule["condition"], page_prefix=m.group(1) if m else pp))


def step_key_for(site: str, rule: dict, fallback: str | None = None) -> str | None:
    ev = rule.get("outcome", {}).get("event") or rule.get("outcome", {}).get("not_event")
    for st in q.get_steps(site):
        if st.get("match") == ev:
            return st["key"]
    return fallback


# ---------------------------------------------------------------- number guard
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def allowed_numbers(values) -> set[float]:
    out = set()
    for v in values:
        if v is None:
            continue
        v = float(v)
        out.update({round(v, 6), round(v, 1), round(v, 2), float(round(v))})
    return out


def numbers_ok(text: str, allowed: set[float]) -> bool:
    """True iff every digit sequence in `text` is one of the verified numbers (any format: %6, 6,1, 1.234, $15)."""
    for tok in _NUM.findall(text or ""):
        cands = {tok.replace(",", ".")}
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", tok):
            cands.add(re.sub(r"[.,]", "", tok))
        if not any(round(float(c), 6) in allowed for c in cands if re.fullmatch(r"\d+(?:\.\d+)?", c)):
            return False
    return True


# A number taken only from the user's question is a claim: it may be repeated only with its source next to it.
CLAIM_SOURCE = re.compile(r"(sordu|sorduğ|dedi|dediğ|belirtti|belirttiğ|iddia|yazdı|yazdığ|söyledi|söylediğ|bahsetti|"
                          r"bahsettiğ|verdiğin|ilettiğ)", re.I)
CLAIM_WINDOW = 30


def unverified_numbers(text: str, allowed: set[float], claims: set[float] = frozenset()) -> list[str]:
    """Numbers in `text` that are neither verified (`allowed`, from tools) nor a user claim (`claims`, from the
    question) cited with its source within CLAIM_WINDOW characters ("sorduğun %90"). agent.md "Number guard"."""
    bad = []
    for m in _NUM.finditer(text or ""):
        tok = m.group(0)
        if numbers_ok(tok, allowed):
            continue
        if claims and numbers_ok(tok, set(claims)):
            window = text[max(0, m.start() - CLAIM_WINDOW):m.end() + CLAIM_WINDOW]
            if CLAIM_SOURCE.search(window):
                continue
        bad.append(tok)
    return bad


# ---------------------------------------------------------------- templates
def _cond_phrase(rule: dict) -> str:
    c = rule.get("condition", {})
    if c.get("after_event") or c.get("has_event"):
        e = c.get("after_event") or c.get("has_event")
        return COND_PARTICIPLE.get(e, f"'{e}' olayı olan")
    if c.get("has_rage_click"):
        return COND_PARTICIPLE["rage_click"]
    if c.get("has_error"):
        return COND_PARTICIPLE["js_error"]
    if c.get("page_prefix"):
        return f"{c['page_prefix']} sayfasını açan"
    if c.get("has_signal"):
        return SIGNAL_PARTICIPLE.get(c["has_signal"], "")
    return ""


def template_text(rule: dict, f: dict) -> dict:
    """Deterministic Turkish title/detail/action from verified numbers only (always passes numbers_ok)."""
    dev = DEVICE_ADV.get(rule.get("cohort", {}).get("device"), "")
    cond = _cond_phrase(rule)
    oc = rule["outcome"]
    ra, rc = pct(f["rate_ad"]), pct(f["rate_cmp"])
    who = " ".join(x for x in (dev, cond, "ziyaretçilerde") if x)
    who = who[0].upper() + who[1:]
    if "exit_within_s" in oc:
        s = oc["exit_within_s"]
        title = f"{who} {s} saniye içinde ayrılma oranı yüksek (%{ra})"
        what = f"{s} saniye içinde ayrılma oranı"
    else:
        noun = EVENT_NOUN.get(oc.get("event") or oc.get("not_event"), f"'{oc.get('event') or oc.get('not_event')}'")
        title = f"{who} {noun} oranı yalnızca %{ra}" if "not_event" in oc else f"{who} {noun} oranı %{ra}"
        what = f"{noun} oranı"
    parts = []
    ce = rule.get("condition", {}).get("after_event") or rule.get("condition", {}).get("has_event")
    if f.get("cond_share") is not None and ce:
        parts.append(f"Bu reklamdan {dev + ' ' if dev else ''}gelenlerde {EVENT_NOUN.get(ce, ce)} oranı %{pct(f['cond_share'])}.")
    parts.append(f"Bu reklamda {who[0].lower() + who[1:]} {what} %{ra}; diğer reklamlarda aynı grupta %{rc}.")
    parts.append(f"Karşılaştırma {f['n_ad']} ve {f['n_cmp']} oturum üzerinden yapıldı (p={f['p_value_str']}).")
    c = rule.get("condition", {})
    if "exit_within_s" in oc or c.get("page_prefix"):
        action = "Reklamdaki vaat (fiyat, indirim, görsel) ile sayfa içeriğini eşitle."
    elif c.get("has_rage_click"):
        action = "Öfke tıklaması alan öğeyi bul ve çalışır hâle getir."
    elif c.get("has_error") or c.get("has_signal") in ("js_error", "api_error"):
        action = "Bu adımdaki hatayı düzelt."
    elif c.get("has_signal") in ("rage_click", "dead_click", "button_retry"):
        action = "Tıklanan ama tepki vermeyen öğeyi bul ve çalışır hâle getir."
    elif c.get("has_signal") == "slow_load":
        action = "Sayfanın yüklenme süresini kısalt (görseller, betikler)."
    elif c.get("after_event") == "size_chart_open":
        action = "Beden tablosunu mobilde alt sayfa olarak aç; 'Sepete ekle' butonu sabit kalsın."
    else:
        action = "Bu adımdaki engeli kaldır ve değişikliği A/B test ile doğrula."
    return {"title": title, "detail": " ".join(parts), "action": action}


def fmt_p(p: float) -> str:
    return "<0,001" if p < 0.001 else f"{p:.3f}".replace(".", ",")


# ---------------------------------------------------------------- verification (compare_cohorts + money + evidence)
def verify_rule(site: str, rule: dict, date_from=None, date_to=None, full: bool = True,
                step_fallback: str | None = None) -> dict:
    """Run the cohort test for a validated rule. full=True also computes lost_per_day, evidence, cond_share."""
    base = base_filters(site, date_from, date_to)
    a = q.filters_from_rule(rule, base)
    b = group_b(rule, base)
    t = q.compare_cohorts(rule, a, b, rule_b=rule_b_for(rule))
    neg = "not_event" in rule["outcome"]
    out = {"rule": rule, "passed": bool(t["passed"]), "direction_ok": t["direction_ok"], "p_value": t["p_value"],
           "n_ad": t["a"]["n"], "n_cmp": t["b"]["n"],
           "rate_ad": t["a"]["positive_rate"] if neg else t["a"]["rate"],
           "rate_cmp": t["b"]["positive_rate"] if neg else t["b"]["rate"],
           "step_key": step_key_for(site, rule, step_fallback), "device": rule["cohort"].get("device")}
    ad_id = rule["cohort"].get("ad_id")
    if full and t["passed"]:
        ce = rule["condition"].get("after_event") or rule["condition"].get("has_event")
        out["cond_share"] = (q.cohort_rate({"outcome": {"event": ce}}, a)["rate"] if ce else None)
        out["lost_share"] = q.lost_share(rule, base.with_(ad_id=ad_id) if ad_id else base)
        row = None
        if ad_id:
            rows, _ = ad_table(base)
            row = next((r for r in rows if r["ad_id"] == ad_id), None)
        lpd = (row or {}).get("lost_per_day") or 0.0  # compute_losses (same number as Kampanyalar)
        out["ad_lost_per_day"] = lpd
        out["lost_per_day"] = round(min(lpd, lpd * out["lost_share"]), 2)
        out["ad_name"] = (row or {}).get("name")
        out["currency"] = (row or {}).get("currency")
        out["evidence"] = q.evidence(rule, a, 6)
        out["days"] = base.days
    return out


def facts_of(v: dict) -> dict:
    """Display facts + allowed numbers for the writer."""
    rule = v["rule"]
    f = {"rate_ad": v["rate_ad"], "rate_cmp": v["rate_cmp"], "n_ad": v["n_ad"], "n_cmp": v["n_cmp"],
         "p_value": v["p_value"], "p_value_str": fmt_p(v["p_value"]), "cond_share": v.get("cond_share"),
         "lost_per_day": v.get("lost_per_day")}
    vals = [pct(v["rate_ad"]), pct(v["rate_cmp"]), v["rate_ad"] * 100, v["rate_cmp"] * 100, v["n_ad"], v["n_cmp"],
            v["p_value"], round(v["p_value"], 3), 0.001, v.get("lost_per_day"), v.get("ad_lost_per_day")]
    if v.get("cond_share") is not None:
        vals += [pct(v["cond_share"]), v["cond_share"] * 100]
    if "exit_within_s" in rule["outcome"]:
        vals.append(rule["outcome"]["exit_within_s"])
    text_src = " ".join(str(x) for x in [v.get("ad_name"), *rule["condition"].values(), *rule["outcome"].values()])
    vals += [float(n.replace(",", ".")) for n in _NUM.findall(text_src) if re.fullmatch(r"\d+(?:[.,]\d+)?", n)]
    f["allowed"] = allowed_numbers(vals)
    return f


def insert_finding(site: str, ad_id: str | None, v: dict, text: dict) -> dict:
    from ..db import conn
    rule = v["rule"]
    with conn() as c:
        fid = c.execute(
            "INSERT INTO findings (site_id,ad_id,title,detail,step_key,device,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,"
            "lost_per_day,evidence,action,status,origin) VALUES (%(site)s,%(ad)s,%(t)s,%(d)s,%(sk)s,%(dev)s,"
            "%(rule)s::jsonb,%(ra)s,%(na)s,%(rc)s,%(nc)s,%(p)s,%(lpd)s,%(ev)s::jsonb,%(act)s,'pending','agent') "
            "RETURNING id",
            {"site": site, "ad": ad_id, "t": text["title"], "d": text["detail"], "sk": v.get("step_key"),
             "dev": v.get("device"), "rule": json.dumps(rule), "ra": v["rate_ad"], "na": v["n_ad"],
             "rc": v["rate_cmp"], "nc": v["n_cmp"], "p": v["p_value"], "lpd": v.get("lost_per_day") or 0,
             "ev": json.dumps(v.get("evidence") or []), "act": text["action"]}).fetchone()["id"]
    return get_finding(fid, site)


def get_finding(fid: int, site: str | None = None) -> dict | None:
    return q.get_finding(fid, site)


def find_equivalent(site: str, rule: dict, statuses=("pending", "approved")) -> dict | None:
    k = rule_key(rule)
    for fd in q.findings(site, ad_id=rule.get("cohort", {}).get("ad_id")):
        if fd["status"] in statuses and rule_key(fd["rule"]) == k:
            return fd
    return None


def draft_action(site: str, ad_id: str | None, rule: dict, title: str | None = None, detail: str | None = None,
                 action: str | None = None, date_from=None, date_to=None, verified: dict | None = None) -> dict:
    """Persist a pending finding for a rule. The rule is (re)verified here; model-written text is kept only if every
    number in it is a verified number, otherwise the deterministic template is used."""
    types = event_types(site, date_from, date_to)
    rule = validate_rule(dict(rule, cohort=dict(rule.get("cohort") or {}, **({"ad_id": ad_id} if ad_id else {}))), types)
    ex = find_equivalent(site, rule)
    if ex:
        return {**ex, "existing": True}
    v = verified or verify_rule(site, rule, date_from, date_to)
    if not v["passed"]:
        return {"error": "hypothesis failed the cohort test; no finding created",
                "verification": {k: v[k] for k in ("p_value", "n_ad", "n_cmp", "rate_ad", "rate_cmp", "direction_ok")}}
    f = facts_of(v)
    tpl = template_text(rule, f)
    text = {}
    for k, val in (("title", title), ("detail", detail), ("action", action)):
        text[k] = val.strip() if val and numbers_ok(val, f["allowed"]) else tpl[k]
    return insert_finding(site, ad_id, v, text)


# ---------------------------------------------------------------- read tools
def get_ad_metrics(site: str, ad_id: str | None = None, date_from=None, date_to=None, limit: int = MAX_ROWS,
                   goal_id: int | None = None) -> dict:
    base = base_filters(site, date_from, date_to, goal_id=goal_id)
    rows, bench = ad_table(base.with_(ad_id=ad_id) if ad_id else base)
    out = []
    for r in rows[:limit]:
        out.append({"ad_id": r["ad_id"], "name": r["name"], "spend": round(r["spend"]), "sessions": r["sessions"],
                    "goal_sessions": r["goal_sessions"], "cvr_pct": round(r["cvr"] * 100, 1),
                    "lost_money": None if r["lost_money"] is None else round(r["lost_money"]),
                    "lost_per_day": r["lost_per_day"], "low_data": r["low_data"], "loss_status": r["loss_status"],
                    "mobile_share_pct": round(r["mobile_share"] * 100),
                    "worst_step": r["worst_step"] and {"key": r["worst_step"]["key"], "name": r["worst_step"]["name"],
                                                       "rate_pct": round(r["worst_step"]["rate"] * 100, 1),
                                                       "benchmark_pct": round(r["worst_step"]["benchmark_rate"] * 100, 1)}})
    out_note = None if any(r["loss_status"] == "ok" for r in rows) else NO_DATA
    return {"period": {"from": str(base.date_from), "to": str(base.date_to), "days": base.days},
            "note": out_note, "currency": rows[0]["currency"] if rows else None,
            "benchmark_cvr_pct": round(bench * 100, 1), "ads": out}


def get_funnel(site: str, ad_id: str | None = None, breakdown: str | None = None, date_from=None, date_to=None,
               **flt) -> dict:
    base = base_filters(site, date_from, date_to, ad_id=ad_id, **flt)
    fn = q.funnel(base, breakdown if breakdown in ("device", "ad") else None)
    comp = lambda steps: [{"step": s["key"], "count": s["count"], "prev_count": s["prev_count"],  # noqa: E731
                           "rate_prev_pct": round(s["rate_prev"] * 100, 1), "low_data": s["low_data"]} for s in steps]
    first = fn["steps"][0]["count"] if fn["steps"] else 0
    return {"steps": comp(fn["steps"]), "breakdown": [{"key": b["key"], "label": b["label"], "steps": comp(b["steps"])}
                                                       for b in fn["breakdown"][:6]],
            "note": low_note(first) if fn["low_data"] else None}


def get_overview(site: str, date_from=None, date_to=None, **flt) -> dict:
    """The overview cards (app.query.overview) and per-source / per-ad sessions now vs the previous period."""
    f = base_filters(site, date_from, date_to, **flt)
    o = q.overview(f)
    pf = f.prev()
    c = o["cards"]

    def card(k):
        return {"value": c[k]["value"], "prev": c[k]["prev"],
                "delta_pct": None if c[k]["delta_pct"] is None else round(c[k]["delta_pct"] * 100, 1)}

    def by(dim):
        cur = {r["key"]: r for r in q.campaigns(f, dim)["rows"]}
        prv = {r["key"]: r for r in q.campaigns(pf, dim)["rows"]}
        rows = [{"key": k, "sessions": (cur.get(k) or {}).get("sessions", 0),
                 "prev_sessions": (prv.get(k) or {}).get("sessions", 0),
                 "goal_sessions": (cur.get(k) or {}).get("goal_sessions", 0),
                 "prev_goal_sessions": (prv.get(k) or {}).get("goal_sessions", 0)} for k in {**prv, **cur}]
        rows.sort(key=lambda r: -abs(r["sessions"] - r["prev_sessions"]))
        names = ad_names(site) if dim == "ad_id" else {}
        for r in rows:
            if names:
                r["name"] = names.get(r["key"], r["key"])
        return rows[:MAX_ROWS]

    n, pn = c["sessions"]["value"], c["sessions"]["prev"]
    cvr = c["cvr"]
    return {"period": o["period"], "previous_period": {"from": str(pf.date_from), "to": str(pf.date_to),
                                                       "cut_at": pf.cut and pf.cut.strftime("%H:%M")},
            "goal": o["goal"] and o["goal"]["name"],
            "sessions": card("sessions"), "visitors": card("visitors"), "goal_sessions": card("goal_sessions"),
            "cvr": {"value_pct": round(cvr["value"] * 100, 1), "prev_pct": round(cvr["prev"] * 100, 1),
                    "delta_pp": None if cvr.get("delta_pp") is None else round(cvr["delta_pp"] * 100, 1)},
            "low_data": o["low_data"] or q.low(pn),
            "note": low_note(n, pn) if o["low_data"] or q.low(pn) else None,
            "by_source": by("source"), "by_ad": by("ad_id")}


def list_sessions(site: str, ad_id: str | None = None, reached: str | None = None, not_reached: str | None = None,
                  device: str | None = None, goal_reached: bool | None = None, limit: int = 10,
                  date_from=None, date_to=None, prefer_recording: bool = False, **flt) -> dict:
    base = base_filters(site, date_from, date_to, ad_id=ad_id, device=device, **flt)
    lim = max(1, min(int(limit), 40))
    res = q.sessions(base, goal_reached=goal_reached, reached=reached, not_reached=not_reached,
                     limit=lim * 3 if prefer_recording else lim)
    rows = res["rows"]
    if prefer_recording:
        rows = sorted(rows, key=lambda r: not r["has_recording"])[:lim]
    names = ad_names(site)
    return {"total": res["total"], "sessions": [
        {"id": r["id"], "device": r["device"], "duration_s": r["duration_s"], "furthest_step": r["furthest_step"],
         "goal": r["goal_reached"], "rage": r["has_rage_click"], "error": r["has_error"], "recording": r["has_recording"],
         "ad": names.get(r["ad_id"], r["ad_id"])} for r in rows]}


def get_session_timeline(site: str | None, session_id: str, max_lines: int = 18) -> dict:
    d = q.session_detail(session_id, site)  # another site's session: not found
    if not d:
        return {"error": "session not found"}
    lines = d["timeline_text"].splitlines()
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [f"... (+{len(lines) - max_lines + 1} satır)"]
    types = [e["type"] for e in d["events"]]
    ad = ad_names(site).get(d["ad_id"], d["ad_id"]) if site else d["ad_id"]
    return {"session_id": session_id, "device": d["device"], "ad": ad, "duration_s": d["duration_s"],
            "furthest_step": d["furthest_step"], "goal_reached": d["goal_reached"], "timeline": "\n".join(lines),
            "signals": {"rage_click": d["has_rage_click"], "js_error": d["has_error"],
                        "size_chart_open": "size_chart_open" in types, "exit_after_s": d["duration_s"],
                        "has_recording": d["has_recording"]},
            "_types": sorted(set(types)),
            "_pages": sorted({e["path"] for e in d["events"] if e["type"] == "page_view" and e["path"]})}


def compare_cohorts(site: str, rule: dict, date_from=None, date_to=None) -> dict:
    try:
        rule = validate_rule(rule, event_types(site, date_from, date_to))
    except ValueError as e:
        return {"error": f"invalid rule: {e}"}
    v = verify_rule(site, rule, date_from, date_to, full=False)
    return {"rule": rule, "passed": v["passed"], "rate_ad_pct": round(v["rate_ad"] * 100, 1), "n_ad": v["n_ad"],
            "rate_cmp_pct": round(v["rate_cmp"] * 100, 1), "n_cmp": v["n_cmp"], "p_value": round(v["p_value"], 4),
            "direction_ok": v["direction_ok"]}


def get_frustration(site: str, ad_id: str | None = None, device: str | None = None, date_from=None, date_to=None,
                    **flt) -> dict:
    """Frustration of the scope (metrics.md, "Frustration score"); with an ad also the rest of the site."""
    from ..db import fetchone

    def scope(f):
        params: dict = {}
        w = q.core.where(f, params)
        r = fetchone(f"SELECT count(s.frustration_score) AS scored, count(*) FILTER (WHERE s.frustration_score >= "
                     f"{q.frustration.FRUSTRATED_MIN}) AS frustrated, avg(s.frustration_score) AS avg FROM sessions s "
                     f"WHERE {w}", params)
        n = r["scored"]
        return {"scored_sessions": n, "frustrated_sessions": r["frustrated"],
                "frustrated_share": round(r["frustrated"] / n, 4) if n else None,
                "avg_score": round(float(r["avg"]), 1) if r["avg"] is not None else None,
                "low_data": n < LOW_DATA_MIN, "signals": q.frustration.signal_share(w, params)}

    f = base_filters(site, date_from, date_to, ad_id=ad_id, device=device, **flt)
    out = {"ad_id": ad_id, "device": device, "frustrated_min_score": q.frustration.FRUSTRATED_MIN, **scope(f)}
    if ad_id:
        out["others"] = scope(base_filters(site, date_from, date_to, device=device, exclude_ad_id=ad_id, **flt))
    if out["low_data"]:
        out["note"] = low_note(out["scored_sessions"])
    return out


def get_impact(site: str, condition: dict, ad_id: str | None = None, device: str | None = None, date_from=None,
               date_to=None, **flt) -> dict:
    """The impact card (app.query.impact): matched vs other sessions, the z-test and the loss share."""
    f = base_filters(site, date_from, date_to, ad_id=ad_id, device=device, **flt)
    if isinstance(condition, dict) and "page_prefix" in condition and isinstance(condition["page_prefix"], str):
        condition = {"page_prefix": redact.unmask_prefix(condition["page_prefix"])}
    r = q.impact(f, condition)
    r["matched"]["rate_pct"] = None if r["matched"]["rate"] is None else round(r["matched"]["rate"] * 100, 1)
    r["others"]["rate_pct"] = None if r["others"]["rate"] is None else round(r["others"]["rate"] * 100, 1)
    return r


MAX_SUMMARIES = 10


def summarize_sessions(site: str, session_ids: list[str] | None = None, ad_id: str | None = None,
                       goal_reached: bool | None = None, device: str | None = None, date_from=None, date_to=None,
                       model=None, **flt) -> dict:
    """3-4 sentence summaries of at most 10 sessions (app.agent.summary: cached, number-guarded; template when the
    agent is off). Without ids: the 10 most recent sessions of the ad / goal / device filter."""
    from concurrent.futures import ThreadPoolExecutor
    from . import summary as S
    ids = [str(x) for x in (session_ids or []) if x][:MAX_SUMMARIES]
    total = None
    if not ids:
        base = base_filters(site, date_from, date_to, ad_id=ad_id, device=device, **flt)
        res = q.sessions(base, goal_reached=goal_reached, limit=MAX_SUMMARIES)
        ids, total = [r["id"] for r in res["rows"]], res["total"]

    def one(sid: str) -> dict:
        try:
            r = S.summarize(sid, site, model=model)
            return {"session_id": sid, "summary": r["text"], "source": r["source"]}
        except LookupError:
            return {"session_id": sid, "error": "session not found"}
        except S.AgentOff:
            d = q.session_detail(sid, site)
            _, facts = S._input(d, S._step_names(site))
            return {"session_id": sid, "summary": S.template(facts), "source": "template"}

    with ThreadPoolExecutor(max_workers=5) as ex:
        out = list(ex.map(one, ids))
    r = {"sessions": out, "count": len(out)}
    if total is not None:
        r["matching_sessions"] = total
    return r


def get_element_metrics(site: str, path: str, ad_ids: list[str], device: str = "mobile", date_from=None, date_to=None,
                        **flt) -> dict:
    """Heatmap comparison (app.query.heatmap.heatmap_compare) without the points: one ad vs the others, or two ads."""
    ids = [str(x) for x in (ad_ids or []) if x]
    if not ids:
        return {"error": "ad_ids needs one or two ad ids"}
    a, b = ids[0], (ids[1] if len(ids) > 1 else q.heatmap.OTHERS)
    if a == b:
        return {"error": "the two ads must differ"}
    f = base_filters(site, date_from, date_to, **{k: v for k, v in flt.items() if k not in ("ad_id", "device")})
    try:
        r = q.heatmap_compare(f, redact.unmask_prefix(path) if isinstance(path, str) else path,
                              "desktop" if device == "desktop" else "mobile", a, b)
    except ValueError as e:
        return {"error": str(e)}
    for side in ("a", "b"):
        for k in ("points", "max", "total"):
            r[side].pop(k, None)
    for e in r["elements"]:
        for k in ("key", "x", "y"):
            e.pop(k, None)
        for side in ("a", "b"):
            for m in ("visible_rate", "click_rate", "goal_rate"):
                v = e[side].get(m)
                e[side][m + "_pct"] = None if v is None else round(v * 100, 1)
    r.pop("width", None)
    r.pop("height", None)
    return r


def get_errors(site: str, ad_id: str | None = None, device: str | None = None, date_from=None, date_to=None,
               **flt) -> dict:
    """Error groups (app.query.errors) with sessions, share and the impact condition for get_impact."""
    f = base_filters(site, date_from, date_to, ad_id=ad_id, device=device, **flt)
    r = q.errors(f, limit=15)
    names = ad_names(site)
    for g in r["groups"]:
        g["share_pct"] = None if g.get("share") is None else round(g["share"] * 100, 1)
        g["sample_sessions"] = g.get("sample_sessions", [])[:3]
        g["ads"] = [{"ad": names.get(a.get("ad_id"), a.get("ad_id")) or "reklamsız", "sessions": a["sessions"]}
                    for a in g.get("ads", [])[:5]]
    if r.get("low_data"):
        r["note"] = low_note(r["total_sessions"])
    return r


PIXEL_STATUS_TEXT = {
    "no_pixel": "Dönemde hiçbir sayfada Meta Pixel görülmedi.",
    "pixel_missing_pages": "Bazı sayfalarda Pixel kodu yok (Events Manager > Veri kaynakları > Pixel > Genel bakış).",
    "pixel_blocked_high": "Pixel'in yüklenmediği oturum payı yüksek; reklam engelleyici / tarayıcı koruması olası.",
    "pixel_undercount": "Pixel bazı olayları bizim kaydımızdan belirgin az gönderiyor.",
    "pixel_overcount": "Pixel bazı olayları bizim kaydımızdan belirgin fazla gönderiyor (çift tetikleme olası).",
    "capi_failing": "Conversions API gönderimlerinin bir kısmı başarısız (Events Manager > Tanılama).",
    "no_dedup": "CAPI olaylarının çoğu Pixel olayıyla eşleşmiyor; Meta tekilleştiremez.",
}


def get_pixel_health(site: str, date_from=None, date_to=None, **flt) -> dict:
    """Pixel health (app.query.pixel) for the agent: statuses with their numbers, per event counts, pages, browsers."""
    from ..query.pixel import pixel_health
    f = base_filters(site, date_from, date_to, **flt)
    h = pixel_health(f, with_quality=True)

    def pct(v):
        return None if v is None else round(v * 100, 1)
    events = [{"meta_event": e["meta_event"], "our_events": e["ours"], "our_goal_sessions": e["goal_sessions"],
               "pixel_events_loaded": e["pixel"], "pixel_vs_ours_pct": pct(e["pixel_ratio"]),
               "capi": e["capi"], "meta_reported": e["meta_reported"], "meta_action_type": e["action_type"],
               "is_primary_goal": e["is_primary"]} for e in h["events"]]
    nl = h["not_loaded"]
    out = {"status": h["status"],
           "statuses": [{"code": s["code"], "meaning": PIXEL_STATUS_TEXT.get(s["code"]), "numbers": s["numbers"]}
                        for s in h["statuses"]],
           "pixel": h["pixel"], "events": events,
           "pages_without_pixel": [{**p, "share_pct": pct(p["share"])} for p in h["pages_without_pixel"][:8]],
           "pixel_not_loaded": {"sessions": nl["sessions"], "sessions_with_pixel": nl["base"], "pct": pct(nl["share"]),
                                "by_browser": [{**b, "pct": pct(b["share"])} for b in nl["by_browser"][:6]],
                                "by_device": [{**b, "pct": pct(b["share"])} for b in nl["by_device"][:4]]},
           "dedup": {**h["dedup"], "pct": pct(h["dedup"]["rate"])}, "capi_latency_s": h["latency_s"],
           "event_match_quality": h["dataset_quality"],
           "note": ("Meta'nın saydığı sayı (meta_reported) birincil hedef için Ölçüm denetimindeki toplamla aynıdır. "
                    "Pixel sayısı yalnızca Pixel'in yüklendiği sayfalardaki olaylardır.")}
    if h["dataset_quality"] and not h["dataset_quality"].get("available"):
        out["event_match_quality"] = {"available": False, "reason": h["dataset_quality"].get("reason")}
    return out


def get_audience_quality(site: str, ad_id: str | None = None, date_from=None, date_to=None, **flt) -> dict:
    """Visitor quality per ad (app.query.quality.audience) with ad names and percentages."""
    from ..query import quality
    f = base_filters(site, date_from, date_to, **flt)
    r = quality.audience(f, ad_id)
    names = ad_names(site)

    def pct(v):
        return None if v is None else round(v * 100, 1)

    def ad_out(a):
        if not a:
            return None
        return {**({"ad": names.get(a["ad_id"], a["ad_id"])} if "ad_id" in a else {}),
                "scored_sessions": a["scored"], "qualified_sessions": a["qualified"],
                "qualified_pct": pct(a.get("qualified_share")),
                **({"avg_quality_pct": pct(a["avg_quality"])} if "avg_quality" in a else {}), "low_data": a["low_data"]}
    out = {"mode": "Öğrenen mod" if r["mode"] == "learned" else "Basit mod", "model_version": r["model_version"],
           "qualified_threshold_pct": pct(r["qualified_min"]), "ads": [ad_out(a) for a in r["ads"][:12]],
           "model_test": None if not r["model"] else {"auc": r["model"]["auc"], "brier": r["model"]["brier"]},
           "strongest_features": r["top_features"], "trained_on_sample": r["is_sample"]}
    if r["mode"] == "simple":
        out["learning_progress"] = {k: r["progress"][k] for k in ("sessions", "goals", "missing_sessions", "missing_goals")}
    if "comparison" in r:
        c = r["comparison"]
        out["comparison"] = {"ad": ad_out(c["ad"]), "other_ads": ad_out(c["others"]), "p": c.get("p"),
                             "significant": c.get("significant", False)}
    if any(a["low_data"] for a in r["ads"]):
        out["note"] = f"{LOW_DATA_MIN} puanlanmış oturumun altındaki reklamlar az veri: kesin sonuç çıkarma."
    return out


def compare_matrix(site: str, rows: str = "ad", cols: str = "funnel_step", metric: str = "reach",
                   attribution: str = "last", date_from=None, date_to=None, **flt) -> dict:
    """The Karşılaştırma matrix (app.query.compare) in compact form for the model."""
    f = base_filters(site, date_from, date_to, **flt)
    try:
        r = q.compare(f, rows, cols, metric, attribution)
    except ValueError as e:
        return {"error": str(e)}
    rate = metric in ("conversion", "reach", "frustration")
    rlab = {x["key"]: x["label"] for x in r["rows"]}
    clab = {x["key"]: x["label"] for x in r["cols"]}
    keep = {x["key"] for x in r["rows"][:8]}
    out = []
    for c in r["cells"]:
        if c["row"] not in keep:
            continue
        cell = {"row": rlab.get(c["row"], c["row"]), "col": clab.get(c["col"], c["col"]), "low_data": c["low_data"]}
        if rate:
            cell.update(rate_pct=round(c["rate"] * 100, 1), numerator=c["numerator"], denominator=c["denominator"],
                        flag=c["flag"])
        else:
            cell.update(value=c["value"], sessions=c["sessions"])
        out.append(cell)
    flagged = [f"{c['row']} / {c['col']}" for c in out if c.get("flag")]
    return {"rows": [rlab[k] for k in rlab if k in keep], "cols": list(clab.values()), "metric": metric,
            "attribution": attribution, "cells": out, "below": flagged,
            "note": ("Kırmızılar (below) bir satırda toplanıyorsa reklam, bir sütunda toplanıyorsa sitedeki adım "
                     "sorunludur. low_data hücreleri yorumlama.")}


def get_paths(site: str, start: str | None = None, direction: str = "forward", start_kind: str | None = None,
              steps: int = 3, group: str = "exact", date_from=None, date_to=None, **flt) -> dict:
    """The Yollar tree (app.query.paths) in compact form: at most 3 levels and 5 branches per node."""
    f = base_filters(site, date_from, date_to, **flt)
    start = (start or "").strip() or None
    if start and redact.is_masked(start):
        return {"error": f"Maskeli yol tam sayfa olarak aranamaz: '{redact.unmask_prefix(start)}' önekini "
                         "group='first_segment' ile kullan ya da maskesiz bir sayfa seç."}
    kind =start_kind or ("session" if not start else "page" if start.startswith("/") else "event")
    try:
        r = q.paths(f, kind, start, direction, max(1, min(int(steps), 3)), group)
    except ValueError as e:
        return {"error": str(e)}

    def slim(n, depth=0):
        out = {"path": n["path"], "sessions": n["sessions"], "goal_sessions": n["goal_sessions"],
               "rate_pct": None if n["rate"] is None else round(n["rate"] * 100, 1), "exits": n["exits"],
               "low_data": n["low_data"]}
        kids = [c for c in n["children"] if not c["other"]][:5]
        if kids and depth < 3:
            out["children"] = [slim(c, depth + 1) for c in kids]
        return out
    return {"direction": direction, "anchor": r["anchor"], "tree": slim(r["root"]),
            "note": ("backward: hedefe ulaşan oturumların hedeften önceki sayfaları. exits = o düğümden sonra sayfa "
                     "görmeden çıkanlar. low_data düğümleri yorumlama.")}


def run_query(site: str, spec: dict, date_from=None, date_to=None) -> dict:
    base = base_filters(site, date_from, date_to)
    if isinstance(spec, dict) and ("measures" in spec or spec.get("version") == 2):
        try:
            r = q.run_report(base, spec)
        except ValueError as e:
            return {"error": str(e)}
        return {"columns": [c["key"] for c in r["columns"]], "totals": r["totals"], "sessions": r["sessions"],
                "rows": [{"date": x["date"], "labels": x["labels"], "values": x["values"], "sessions": x["sessions"],
                          "low_data": x["low_data"]} for x in r["rows"][:30]]}
    try:
        r = q.run_query(base, event=spec.get("event"), measure=spec.get("measure", "count"),
                        breakdown=spec.get("breakdown"), granularity=spec.get("granularity", "total"),
                        filters=spec.get("filters"))
    except ValueError as e:
        return {"error": str(e)}
    return {"total": r["total"], "rows": r["rows"][:30]}


# ---------------------------------------------------------------- LangChain tools
TOOL_LABELS = {
    "get_ad_metrics": "Reklam metrikleri okunuyor", "get_funnel": "Huni adımları okunuyor",
    "list_sessions": "Oturumlar listeleniyor", "get_session_timeline": "Oturum zaman çizelgesi okunuyor",
    "compare_cohorts": "Hipotez sınanıyor", "query": "Olay sorgusu çalıştırılıyor",
    "draft_action": "Bulgu taslağı hazırlanıyor", "list_event_types": "Olay türleri okunuyor",
    "get_findings": "Önceki bulgular okunuyor", "get_overview": "Genel bakış ve önceki dönem okunuyor",
    "compare": "Karşılaştırma tablosu okunuyor", "get_paths": "Sayfa yolları okunuyor",
    "get_frustration": "Zorlanma okunuyor", "get_impact": "Etki hesaplanıyor",
    "summarize_sessions": "Oturumlar özetleniyor", "get_element_metrics": "Isı haritası karşılaştırılıyor",
    "get_errors": "Hata grupları okunuyor",
    "get_audience_quality": "Ziyaretçi kalitesi okunuyor",
    "get_pixel_health": "Pixel sağlığı okunuyor",
}
MAX_TOOL_OUTPUT = 7000


def _longest_list(obj, path=()):
    """(length, path) of the longest list inside obj (dicts and lists walked), or (0, None)."""
    best = (len(obj), path) if isinstance(obj, list) and len(obj) > 1 else (0, None)
    items = obj.items() if isinstance(obj, dict) else enumerate(obj) if isinstance(obj, list) else ()
    for k, v in items:
        cand = _longest_list(v, path + (k,))
        if cand[0] > best[0]:
            best = cand
    return best


def fit_output(obj, limit: int | None = None) -> str:
    """JSON text of at most `limit` characters that always parses: the longest list is halved until it fits and
    `truncated: true` is added (agent.md "Tools"). Never a raw slice."""
    limit = limit or MAX_TOOL_OUTPUT
    s = json.dumps(obj, ensure_ascii=False, default=str)
    if len(s) <= limit:
        return s
    obj = json.loads(s)  # a plain copy (default=str applied)
    if not isinstance(obj, dict):
        obj = {"rows": obj}
    obj["truncated"] = True
    while True:
        n, path = _longest_list(obj)
        if not path:
            break
        parent = obj
        for k in path[:-1]:
            parent = parent[k]
        parent[path[-1]] = parent[path[-1]][: n // 2]
        s = json.dumps(obj, ensure_ascii=False)
        if len(s) <= limit:
            return s
    # no list left to shorten: keep the keys, shorten long strings
    for k, v in list(obj.items()):
        if isinstance(v, (str, dict)) and len(json.dumps(v, ensure_ascii=False)) > limit // 4:
            obj[k] = "…"
    s = json.dumps(obj, ensure_ascii=False)
    return s if len(s) <= limit else json.dumps({"truncated": True, "error": "Çıktı çok büyük; daha dar bir filtre dene."},
                                                 ensure_ascii=False)


def digits(text: str) -> set[float]:
    """Every number in a text, in the forms numbers_ok accepts (6,1 / 1.234 / 0.05)."""
    out = set()
    for tok in _NUM.findall(text or ""):
        for c in (tok.replace(",", "."), re.sub(r"[.,]", "", tok)):
            if re.fullmatch(r"\d+(?:\.\d+)?", c):
                out |= allowed_numbers([float(c)])
    return out


class Sink:
    """Per-run collector: numbers the tools returned (number guard), findings created (SSE), raw outputs."""
    def __init__(self):
        self.numbers: set[float] = set()
        self.findings: list[dict] = []
        self.outputs: list[str] = []
        self._sent = 0

    def new_findings(self) -> list[dict]:
        out = self.findings[self._sent:]
        self._sent = len(self.findings)
        return out


def make_tools(site: str, date_from, date_to, sink: Sink, defaults: dict | None = None) -> list:
    """The agent's tools. Site and period are bound here by code; the model never chooses them.
    `defaults` are the screen-context filters: an argument left out takes them, "" drops that filter.
    Every tool returns JSON text and never raises: errors come back as {"error": ...} so the model can recover."""
    from langchain_core.tools import tool
    dflt = dict(defaults or {})

    def opt(value, key):
        if value is None:
            return dflt.get(key)
        return None if value == "" else value

    def rest(*given) -> dict:
        """Context filters the tool has no argument for (always applied; goal included)."""
        return {k: v for k, v in dflt.items() if k not in given}

    def emit(fn):
        try:
            obj = fn()
        except Exception as e:  # noqa: BLE001
            obj = {"error": f"{type(e).__name__}: {e}"}
        obj = redact.redact_obj(obj)  # before the number guard and the model see it (agent.md, "Privacy")
        s = fit_output(obj)
        sink.numbers |= digits(s)
        sink.outputs.append(s)
        return s

    @tool("get_ad_metrics", parse_docstring=True)
    def t_ad_metrics(ad_id: str | None = None) -> str:
        """Reklam metrikleri (Kampanyalar ile aynı sayılar): harcama, oturum, hedef, dönüşüm, kaybedilen para
        (lost_money, lost_per_day), loss_status, mobil payı ve en zayıf huni adımı (worst_step). Kayba göre sıralı.

        Args:
            ad_id: İsteğe bağlı; yalnızca bu reklam.
        """
        return emit(lambda: get_ad_metrics(site, opt(ad_id, "ad_id"), date_from, date_to, goal_id=dflt.get("goal_id")))

    @tool("get_overview", parse_docstring=True)
    def t_overview(ad_id: str | None = None, device: str | None = None, source: str | None = None) -> str:
        """Genel bakış kartları (oturum, ziyaretçi, hedef, dönüşüm oranı) bu dönem ve önceki dönem, değişim
        (delta_pct yüzde, dönüşüm için delta_pp puan) ve kaynak / reklam bazında oturumların önceki döneme göre
        değişimi. "Neden düştü / arttı" sorularında önce bunu çağır. note doluysa az veri vardır: neden söyleme.

        Args:
            ad_id: İsteğe bağlı reklam; boş dize filtreyi kaldırır.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
            source: meta, google, direct, organic_social, email, referral; boş dize filtreyi kaldırır.
        """
        return emit(lambda: get_overview(site, date_from, date_to, ad_id=opt(ad_id, "ad_id"),
                                         device=opt(device, "device"), source=opt(source, "source"),
                                         **rest("ad_id", "device", "source")))

    @tool("compare", parse_docstring=True)
    def t_compare_matrix(rows: str = "ad", cols: str = "funnel_step", metric: str = "reach",
                         attribution: str = "last") -> str:
        """Karşılaştırma matrisi: satır × sütun hücrelerinde oran, pay/payda, low_data ve desen işareti (flag="below":
        aynı sütundaki diğer satırlardan anlamlı düşük, p<0.05). "Kayıp reklamdan mı, siteden mi?" sorusunda
        rows="ad", cols="funnel_step", metric="reach" kullan.

        Args:
            rows: ad, adset, campaign, utm_campaign, device, source, browser, landing_path, funnel_step.
            cols: rows ile aynı boyutlardan biri.
            metric: conversion, reach (yalnızca cols=funnel_step), visitors, events.
            attribution: last (oturumun reklamı) veya first (ziyaretçinin ilk reklamı).
        """
        return emit(lambda: compare_matrix(site, rows, cols, metric, attribution, date_from, date_to, **dflt))

    @tool("get_paths", parse_docstring=True)
    def t_paths(start: str | None = None, direction: str = "forward", ad_id: str | None = None,
                device: str | None = None, group: str = "exact") -> str:
        """Yol keşfi (Yollar): oturumların bir başlangıçtan sonra (forward) ya da hedeften önce (backward) hangi
        sayfalara gittiği; her düğümde oturum, hedefe ulaşan, çıkan (exits) ve low_data. Ardışık aynı sayfa tek adım.

        Args:
            start: Boş = oturum başı; "/" ile başlıyorsa sayfa yolu; aksi halde olay adı (ör. add_to_cart).
            direction: forward (sonrası) veya backward (hedeften önce).
            ad_id: İsteğe bağlı reklam; boş dize filtreyi kaldırır.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
            group: exact (tam yol) veya first_segment (ilk yol parçasına göre grupla, ör. /siparis/*).
        """
        return emit(lambda: get_paths(site, start, direction, group=group, date_from=date_from, date_to=date_to,
                                      ad_id=opt(ad_id, "ad_id"), device=opt(device, "device"),
                                      **rest("ad_id", "device")))

    @tool("get_funnel", parse_docstring=True)
    def t_funnel(ad_id: str | None = None, device: str | None = None, breakdown: str | None = None) -> str:
        """Huni adımları (sayı, önceki adımın sayısı ve geçiş oranı, low_data).

        Args:
            ad_id: İsteğe bağlı; yalnızca bu reklamın oturumları. Boş dize filtreyi kaldırır.
            device: İsteğe bağlı cihaz; boş dize filtreyi kaldırır.
            breakdown: "device" (cihaz kırılımı) veya "ad" (reklam kırılımı).
        """
        return emit(lambda: get_funnel(site, opt(ad_id, "ad_id"), breakdown, date_from, date_to,
                                       device=opt(device, "device"), **rest("ad_id", "device", "goal_id")))

    @tool("list_sessions", parse_docstring=True)
    def t_sessions(ad_id: str | None = None, reached: str | None = None, not_reached: str | None = None,
                   device: str | None = None, goal_reached: bool | None = None, limit: int = 10) -> str:
        """Oturum listesi. Düşenler için reached=<önceki adım>, not_reached=<zayıf adım>; geçenler için reached=<zayıf adım>.

        Args:
            ad_id: Reklam kimliği.
            reached: Ulaşılan huni adımı anahtarı (virgülle birden çok).
            not_reached: Ulaşılmayan huni adımı anahtarı.
            device: mobile, desktop veya tablet.
            goal_reached: Hedefe ulaşanlar (true) ya da ulaşmayanlar (false).
            limit: En fazla 40.
        """
        return emit(lambda: list_sessions(site, opt(ad_id, "ad_id"), reached, not_reached, opt(device, "device"),
                                          goal_reached, limit, date_from, date_to, prefer_recording=True,
                                          **rest("ad_id", "device")))

    @tool("get_session_timeline", parse_docstring=True)
    def t_timeline(session_id: str) -> str:
        """Bir oturumun Türkçe zaman çizelgesi ve sinyalleri (öfke tıklaması, hata, beden tablosu, süre).

        Args:
            session_id: Oturum kimliği.
        """
        def run():
            r = get_session_timeline(site, session_id)
            r.pop("_types", None)
            r.pop("_pages", None)
            return r
        return emit(run)

    @tool("list_event_types", parse_docstring=True)
    def t_event_types() -> str:
        """Bu sitede bu dönemde görülen olay türleri ve sayıları. Kurallarda yalnızca bu adlar kullanılabilir."""
        return emit(lambda: [{"type": e["type"], "count": e["count"]}
                             for e in q.events_catalogue(base_filters(site, date_from, date_to))])

    @tool("get_findings", parse_docstring=True)
    def t_findings(ad_id: str | None = None) -> str:
        """Önceki bulgular (bekleyen, onaylanan, reddedilen). Reddedilen kuralları tekrar önerme.

        Args:
            ad_id: İsteğe bağlı; yalnızca bu reklam.
        """
        return emit(lambda: [{"id": f["id"], "status": f["status"], "title": f["title"], "rule": f["rule"],
                              "lost_per_day": f["lost_per_day"]} for f in q.findings(site, ad_id=ad_id, limit=10)])

    @tool("compare_cohorts", parse_docstring=True)
    def t_compare(rule: dict) -> str:
        """Bir hipotezi istatistiksel olarak sınar: kural kohortu vs aynı cihazdaki diğer reklamlar
        (iki oran z-testi). passed=true için p<0,05, iki tarafta en az 30 oturum ve doğru yön gerekir.

        Args:
            rule: {"cohort": {"ad_id": ..., "device": ...}, "condition": {after_event | has_event | has_rage_click |
                has_error | page_prefix | has_signal}, "outcome": {event | not_event | exit_within_s}}. has_signal bir
                zorlanma sinyalidir: rage_click, dead_click, js_error, api_error, slow_load, button_retry, field_retry,
                page_loop, quick_skim, low_activity.
        """
        return emit(lambda: compare_cohorts(site, rule, date_from, date_to))

    @tool("get_frustration", parse_docstring=True)
    def t_frustration(ad_id: str | None = None, device: str | None = None) -> str:
        """Zorlanma: kapsamdaki puanlanmış oturumlar, zorlanan oturum sayısı ve payı (puan >= 30), ortalama puan ve
        her sinyali yaşayan oturum sayısı (rage_click, dead_click, js_error, api_error, slow_load, button_retry,
        field_retry, page_loop, quick_skim, low_activity). ad_id verilirse diğer reklamların oturumları (others) da gelir.

        Args:
            ad_id: İsteğe bağlı reklam; boş dize filtreyi kaldırır.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
        """
        return emit(lambda: get_frustration(site, opt(ad_id, "ad_id"), opt(device, "device"), date_from, date_to,
                                            **rest("ad_id", "device")))

    @tool("get_impact", parse_docstring=True)
    def t_impact(condition: dict, ad_id: str | None = None, device: str | None = None) -> str:
        """Etki kartı: koşulu yaşayan oturumların dönüşümü ile diğerlerininki, z-testi (p, significant) ve anlamlıysa
        reklamın kaybındaki payı (loss). significant=false ise tutar söyleme, farkın anlamlı olmadığını söyle.

        Args:
            condition: Tam olarak biri: {"has_signal": "rage_click"}, {"has_event": "add_to_cart"},
                {"page_prefix": "/checkout"}, {"clicked": {"selector": "button#pay", "path": "/checkout"}},
                {"dropped_before_step": "cart"}, {"error_group": "<get_errors'tan gelen id>"}.
            ad_id: İsteğe bağlı reklam (kayıp payı yalnızca reklamla hesaplanır); boş dize filtreyi kaldırır.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
        """
        return emit(lambda: get_impact(site, condition, opt(ad_id, "ad_id"), opt(device, "device"), date_from,
                                       date_to, **rest("ad_id", "device")))

    @tool("query", parse_docstring=True)
    def t_query(spec: dict) -> str:
        """Serbest olay sorgusu.

        Args:
            spec: {event, measure: count|visitors|sessions, breakdown: ad|device|path|source|browser|os,
                granularity: total|day, filters: [{field, op, value}]}.
        """
        return emit(lambda: run_query(site, spec, date_from, date_to))

    @tool("draft_action", parse_docstring=True)
    def t_draft(ad_id: str, rule: dict, title: str | None = None, detail: str | None = None,
                action: str | None = None) -> str:
        """Testi geçen bir hipotezden onay bekleyen bulgu oluşturur. Kod kuralı yeniden sınar; geçmezse bulgu
        yazılmaz. Metinlerdeki her sayı doğrulanmış sayılardan olmalı, yoksa şablon metin kullanılır.

        Args:
            ad_id: Reklam kimliği.
            rule: compare_cohorts ile geçen kural.
            title: Tek cümle, sorunu söyler.
            detail: 2-3 cümle; bu reklamdaki oran ile diğer reklamlardaki oranı karşılaştırır.
            action: Tek, somut öneri.
        """
        def run():
            r = draft_action(site, ad_id, rule, title, detail, action, date_from, date_to)
            if "error" in r:
                return r
            sink.findings.append(r)
            return {"finding_id": r["id"], "existing": bool(r.get("existing")), "title": r["title"],
                    "action": r["action"], "rate_ad": r["rate_ad"], "n_ad": r["n_ad"], "rate_cmp": r["rate_cmp"],
                    "n_cmp": r["n_cmp"], "p_value": r["p_value"], "lost_per_day": r["lost_per_day"],
                    "evidence_sessions": [e["session_id"] for e in r["evidence"][:3]]}
        return emit(run)

    @tool("summarize_sessions", parse_docstring=True)
    def t_summarize(session_ids: list[str] | None = None, ad_id: str | None = None,
                    goal_reached: bool | None = None, device: str | None = None) -> str:
        """En fazla 10 oturumun 3-4 cümlelik özeti (maskeli zaman çizelgesinden). session_ids verilmezse reklam, hedef
        ve cihaz filtresine uyan en yeni 10 oturum özetlenir. Özetler model metnidir; içlerindeki sayıları metrik
        olarak sunma, ortak davranışı anlat.

        Args:
            session_ids: İsteğe bağlı oturum kimlikleri (en fazla 10).
            ad_id: İsteğe bağlı reklam; boş dize filtreyi kaldırır.
            goal_reached: true yalnız hedefe ulaşanlar, false yalnız ulaşmayanlar.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
        """
        return emit(lambda: summarize_sessions(site, session_ids, opt(ad_id, "ad_id"), goal_reached,
                                               opt(device, "device"), date_from, date_to, **rest("ad_id", "device")))

    @tool("get_element_metrics", parse_docstring=True)
    def t_elements(path: str, ad_ids: list[str], device: str = "mobile") -> str:
        """Isı haritası karşılaştırması: bir sayfadaki ana öğeler için iki grupta görünme, tıklama ve tıklayanların
        hedefe ulaşma oranı (pay/payda, az veri, z-testi p, differs). ad_ids tek reklamsa diğer tüm trafikle,
        iki reklamsa birbiriyle karşılaştırılır. low_data olan oranları yorumlama; differs boşsa fark anlamlı değil.

        Args:
            path: Sayfa yolu, ör. "/products/kaban".
            ad_ids: Bir ya da iki reklam kimliği.
            device: mobile (tablet dahil) ya da desktop.
        """
        return emit(lambda: get_element_metrics(site, path, ad_ids, device, date_from, date_to,
                                                **rest("ad_id", "device")))

    @tool("get_errors", parse_docstring=True)
    def t_errors(ad_id: str | None = None, device: str | None = None) -> str:
        """Hata grupları: JS hataları (mesaj + dosya + satır) ve API hataları (yöntem + yol + durum); her grupta
        etkilenen oturum sayısı ve payı, reklamlar, cihaz ve tarayıcı dağılımı, örnek oturumlar ve get_impact için
        condition ({"error_group": id}).

        Args:
            ad_id: İsteğe bağlı reklam; boş dize filtreyi kaldırır.
            device: mobile, desktop veya tablet; boş dize filtreyi kaldırır.
        """
        return emit(lambda: get_errors(site, opt(ad_id, "ad_id"), opt(device, "device"), date_from, date_to,
                                       **rest("ad_id", "device")))

    @tool("get_audience_quality", parse_docstring=True)
    def t_quality(ad_id: str | None = None) -> str:
        """Ziyaretçi kalitesi: oturumun ilk 60 saniyesinden (hedeften önce) hesaplanan, hedefe ulaşma olasılığı
        tahmini. Reklam başına puanlanmış oturum, ortalama kalite ve kaliteli ziyaretçi payı; mod (Basit / Öğrenen),
        kaliteli eşiği, modelin test sonucu ve en güçlü özellikler. ad_id verilirse o reklam diğer reklamlarla
        karşılaştırılır (z-testi). "Ucuz ama kalitesiz trafik" sorusu için kullan.

        Args:
            ad_id: İsteğe bağlı reklam; verilirse diğer reklamlarla karşılaştırılır.
        """
        return emit(lambda: get_audience_quality(site, opt(ad_id, "ad_id"), date_from, date_to, **rest("ad_id")))

    @tool("get_pixel_health", parse_docstring=True)
    def t_pixel() -> str:
        """Meta Pixel ve Conversions API sağlığı: Meta olayı başına bizim kaydımız, Pixel'in gönderdiği (yüklendiği
        sayfalarda), CAPI satırları ve Meta'nın raporladığı sayı; Pixel'siz sayfalar, Pixel'in yüklenmediği oturumlar
        (tarayıcı/cihaz), tekilleştirme oranı ve durumlar. "Meta neden az/çok sayıyor?" sorusu için kullan.
        """
        return emit(lambda: get_pixel_health(site, date_from, date_to, **rest()))

    return [t_overview, t_ad_metrics, t_funnel, t_compare_matrix, t_paths, t_sessions, t_timeline, t_event_types,
            t_findings, t_compare, t_query, t_draft, t_frustration, t_impact, t_summarize, t_elements, t_errors,
            t_quality, t_pixel]
