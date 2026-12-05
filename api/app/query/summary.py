"""Genel bakış "Özet": rule-based sentences and next actions (contracts/metrics.md, "Summary"). No model is
involved; every number comes from the functions the other screens read, so the card always equals them."""
from concurrent.futures import ThreadPoolExecutor

from .cohort import z_test
from .core import DEVICE_LABELS, LOW_DATA_MIN, Filters, iso
from .insights import meta_measurement
from .meta import meta_campaigns
from .metrics import findings, funnel, overview
from .sessions import sessions

TREND_MIN = 0.10          # |change| above 10% makes a trend sentence
MAX_SENTENCES = 4
MAX_ACTIONS = 3
EMPTY = "Henüz öne çıkan bir şey yok. Veri arttıkça burada özet görünecek."
SIGN = {"TRY": "₺", "USD": "$", "EUR": "€", "GBP": "£"}
DEVICE_LOC = {"mobile": "mobilde", "desktop": "masaüstünde", "tablet": "tablette"}


# ---------------- Turkish number formats, as the panel shows them (web/lib/format.ts) ----------------
def _group(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def fmt_int(n) -> str:
    return _group(round(n or 0))


def fmt_money(x, currency: str | None) -> str:
    """Whole units: 1172.73 TRY -> ₺1.173."""
    v = _group(round(x or 0))
    s = SIGN.get(currency or "")
    return f"{s}{v}" if s else (f"{v} {currency}" if currency else v)


def fmt_pct(r) -> str:
    """0.015 -> %1,5 ; 0.38 -> %38 (one decimal below 10%)."""
    v = (r or 0) * 100
    txt = f"{v:.1f}" if abs(v) < 10 and v != 0 else f"{v:.0f}"
    if txt.endswith(".0"):
        txt = txt[:-2]
    return "%" + txt.replace(".", ",")


def fmt_points(pp) -> str:
    return f"{abs(pp) * 100:.1f}".replace(".", ",")


# ---------------- sentences ----------------
def _top_loss(tree: dict) -> tuple[dict | None, dict | None]:
    top = tree.get("top_loss_ad")
    if not top or not tree.get("cost_available"):
        return None, None
    ad = next((a for c in tree["campaigns"] for s in c["adsets"] for a in s["ads"] if a["id"] == top["id"]), None)
    if not ad or ad["loss_status"] != "ok" or not ad["lost_money"]:
        return None, None
    cur = tree.get("currency")
    name = ad["name"] or ad["id"]
    lead = f"En çok kaybettiren reklam '{name}'"
    text = (f"{lead}: bu dönemde yaklaşık {fmt_money(ad['lost_money'], cur)} (günde {fmt_money(ad['lost_per_day'], cur)}). "
            f"Dönüşümü {fmt_pct(ad['cvr'])}, diğer reklamlarınki {fmt_pct(ad['baseline_cvr'])}.")
    return ({"kind": "top_loss", "lead": lead, "text": text,
             "numbers": {"lost_money": ad["lost_money"], "lost_per_day": ad["lost_per_day"], "cvr": ad["cvr"],
                         "baseline_cvr": ad["baseline_cvr"], "sessions": ad["sessions"],
                         "goal_sessions": ad["goal_sessions"]},
             "link": f"/campaigns?ad_id={ad['id']}", "link_label": "Kampanyalar'da gör"}, ad)


def _measurement(audit: dict) -> dict | None:
    rows = [r for r in audit.get("rows", []) if r["status"] in ("over", "under")]
    if not audit.get("available") or not rows:
        return None
    r = max(rows, key=lambda r: (abs(r["diff"] or 0), r["ad_id"]))
    name = r["ad_name"] or r["ad_id"]
    cause = "çift sayım olabilir" if r["status"] == "over" else "Pixel bu sayfada çalışmıyor olabilir"
    lead = f"'{name}' için Meta {fmt_int(r['meta_count'])} dönüşüm sayıyor"
    return {"kind": "measurement", "lead": lead,
            "text": f"{lead}, biz {fmt_int(r['our_goal_sessions'])} hedef oturumu görüyoruz; {cause}.",
            "numbers": {"meta_count": r["meta_count"], "our_goal_sessions": r["our_goal_sessions"], "diff": r["diff"]},
            "link": "/campaigns?meta_tab=audit", "link_label": "Ölçüm denetiminde gör", "status": r["status"]}


def _funnel_drop(f: Filters) -> dict | None:
    fn = funnel(f, "device")
    steps = fn["steps"]
    cands = [i for i in range(1, len(steps)) if steps[i]["prev_count"] >= LOW_DATA_MIN]
    if not cands:
        return None
    i = max(cands, key=lambda k: (1 - steps[k]["rate_prev"], -k))
    st, prev = steps[i], steps[i - 1]
    drop = 1 - st["rate_prev"]
    if drop <= 0:
        return None
    lead = f"En büyük kayıp {prev['name']} → {st['name']} adımında"
    text = f"{lead}: {fmt_pct(drop)} düşüş."
    numbers = {"drop": round(drop, 4), "count": st["count"], "prev_count": st["prev_count"]}
    # the device where this drop is largest, only when it differs from the other devices (z-test)
    devs = [b for b in fn["breakdown"] if b["key"] and b["steps"][i]["prev_count"] >= LOW_DATA_MIN]
    if devs:
        d = max(devs, key=lambda b: (1 - b["steps"][i]["rate_prev"], b["key"]))
        ds = d["steps"][i]
        on, oc = st["prev_count"] - ds["prev_count"], st["count"] - ds["count"]
        if on >= LOW_DATA_MIN:
            _, p = z_test(ds["count"], ds["prev_count"], oc, on)
            d_drop, o_drop = 1 - ds["count"] / ds["prev_count"], 1 - oc / on
            if p < 0.05 and d_drop > o_drop:
                loc = DEVICE_LOC.get(d["key"], DEVICE_LABELS.get(d["key"], d["key"]))
                text = (f"{lead}: {fmt_pct(drop)} düşüş; {loc} {fmt_pct(d_drop)}, "
                        f"diğer cihazlarda {fmt_pct(o_drop)}.")
                numbers.update(device=d["key"], device_drop=round(d_drop, 4), other_drop=round(o_drop, 4),
                               p_value=round(p, 4))
    return {"kind": "funnel_drop", "lead": lead, "text": text, "numbers": numbers,
            "link": f"/funnel{'?device=' + numbers['device'] if 'device' in numbers else ''}",
            "link_label": "Huni'de gör"}


def _trend(o: dict) -> dict | None:
    s, c = o["cards"]["sessions"], o["cards"]["cvr"]
    opts = []
    if s["delta_pct"] is not None and abs(s["delta_pct"]) > TREND_MIN:
        opts.append(("sessions", abs(s["delta_pct"])))
    if o["goal"] and c["delta_pct"] is not None and c.get("delta_pp") is not None and abs(c["delta_pct"]) > TREND_MIN:
        opts.append(("cvr", abs(c["delta_pct"])))
    if not opts:
        return None
    which = max(opts, key=lambda x: x[1])[0]
    today = " Bugün aynı saate kadar karşılaştırıldı." if o["period"]["partial_today"] else ""
    if which == "sessions":
        word = "arttı" if s["delta_pct"] > 0 else "azaldı"
        lead = f"Oturumlar önceki döneme göre %{fmt_int(abs(s['delta_pct']) * 100)} {word}"
        return {"kind": "trend", "lead": lead,
                "text": f"{lead} ({fmt_int(s['prev'])} → {fmt_int(s['value'])}).{today}",
                "numbers": {"value": s["value"], "prev": s["prev"], "delta_pct": s["delta_pct"]},
                "link": "/", "link_label": "Grafikte gör"}
    word = "yükseldi" if c["delta_pp"] > 0 else "düştü"
    lead = f"Dönüşüm oranı önceki döneme göre {fmt_points(c['delta_pp'])} puan {word}"
    return {"kind": "trend", "lead": lead,
            "text": f"{lead} ({fmt_pct(c['prev'])} → {fmt_pct(c['value'])}).{today}",
            "numbers": {"value": c["value"], "prev": c["prev"], "delta_pp": c["delta_pp"], "delta_pct": c["delta_pct"]},
            "link": "/", "link_label": "Grafikte gör"}


# ---------------- entry ----------------
def summary(f: Filters, agent_on: bool = False) -> dict:
    f = f.resolved()
    # independent reads on separate pool connections (the endpoint stays under 500 ms on demo data)
    with ThreadPoolExecutor(max_workers=4) as ex:
        jobs = [ex.submit(fn, f) for fn in (meta_campaigns, meta_measurement, overview, _funnel_drop)]
        tree, audit, o, drop = (j.result() for j in jobs)
    top, ad = _top_loss(tree)
    meas = _measurement(audit)
    sentences = [s for s in (top, meas, drop, _trend(o)) if s][:MAX_SENTENCES]

    actions = []
    if ad:
        name = ad["name"] or ad["id"]
        n = sessions(f.with_(ad_id=ad["id"]), goal_reached=False, recording="ok", limit=1)["total"]
        if n:
            actions.append({"kind": "watch_sessions", "title": "Bu reklamın oturumlarını izle",
                            "detail": f"'{name}': hedefe ulaşmayan, kaydı olan {fmt_int(n)} oturum",
                            "link": f"/sessions?ad_id={ad['id']}&goal_reached=false&recording=ok",
                            "requires_agent": False})
    pending = [x for x in findings(f.site, "pending") if x["status"] == "pending"]
    if pending:
        best = max(pending, key=lambda x: (x["lost_per_day"] or 0, -x["id"]))
        actions.append({"kind": "review_finding", "title": "Bekleyen bulguyu incele", "detail": best["title"],
                        "link": "/agent", "finding_id": best["id"], "requires_agent": False})
    if ad and agent_on:
        name = ad["name"] or ad["id"]
        actions.append({"kind": "investigate", "title": "Ajanla incele", "detail": f"'{name}' neden satmıyor?",
                        "link": None, "ad_id": ad["id"], "requires_agent": True})
    no_mapping = bool(audit.get("goal")) and bool(audit.get("rows")) and \
        not (audit["goal"].get("meta_action_type") or "").strip()
    if meas or no_mapping:
        actions.append({"kind": "fix_measurement", "title": "Ölçümü düzelt",
                        "detail": ("Hedefin Meta'daki karşılığını seç" if no_mapping
                                   else "Meta ile bizim sayımız arasındaki farkı incele"),
                        "link": "/settings?tab=goals" if no_mapping else "/campaigns?meta_tab=audit",
                        "requires_agent": False})
    return {"sentences": sentences, "empty": EMPTY if not sentences else None, "actions": actions[:MAX_ACTIONS],
            "currency": tree.get("currency"), "as_of": iso(f.as_of)}
