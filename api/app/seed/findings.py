"""Seed findings: computed from the generated data through app.query (nothing typed in)."""
import json

from .. import query as q
from ..db import conn
from .gen import AD1, AD3, SITE


def _pct(x: float) -> int:
    return round(x * 100)


def _insert(c, **k) -> int:
    return c.execute(
        "INSERT INTO findings (site_id,ad_id,title,detail,step_key,device,rule,rate_ad,n_ad,rate_cmp,n_cmp,p_value,"
        "lost_per_day,evidence,action,status,origin) VALUES (%(site)s,%(ad_id)s,%(title)s,%(detail)s,%(step_key)s,"
        "%(device)s,%(rule)s::jsonb,%(rate_ad)s,%(n_ad)s,%(rate_cmp)s,%(n_cmp)s,%(p)s,%(lpd)s,%(ev)s::jsonb,%(action)s,"
        "'pending','seed') RETURNING id", k).fetchone()["id"]


def create_findings(verbose: bool = True) -> list[int]:
    base = q.Filters(site=SITE).resolved()
    rows, _ = q.ad_rows(base)
    by = {r["ad_id"]: r for r in rows}
    out = []
    with conn() as c:
        c.execute("DELETE FROM findings WHERE site_id=%s AND origin='seed'", (SITE,))

        # 1) villain ad, mobile, size chart -> no add_to_cart
        r1 = {"cohort": {"ad_id": AD1, "device": "mobile"}, "condition": {"after_event": "size_chart_open"},
              "outcome": {"not_event": "add_to_cart"}}
        a = q.filters_from_rule(r1, base)
        b = base.with_(exclude_ad_id=AD1, device="mobile")
        t = q.compare_cohorts(r1, a, b)
        opened = q.cohort_rate({"outcome": {"event": "size_chart_open"}}, a)["rate"]
        lpd = min(by[AD1]["lost_per_day"] or 0, (by[AD1]["lost_per_day"] or 0) * q.lost_share(r1, base.with_(ad_id=AD1)))
        ev = q.evidence(r1, a, 5)
        out.append(_insert(
            c, site=SITE, ad_id=AD1, title="Mobilde beden tablosu açılınca 'Sepete ekle' butonu görünmüyor",
            detail=(f"Bu reklamdan mobilde gelenlerin %{_pct(opened)}'i beden tablosunu açıyor; açanların yalnızca "
                    f"%{_pct(t['a']['positive_rate'])}'si sepete ekliyor. Diğer reklamlarda bu oran "
                    f"%{_pct(t['b']['positive_rate'])}. Açanların birçoğu aynı noktaya art arda tıklayıp çıkıyor."),
            step_key="cart", device="mobile", rule=json.dumps(r1), rate_ad=t["a"]["positive_rate"], n_ad=t["a"]["n"],
            rate_cmp=t["b"]["positive_rate"], n_cmp=t["b"]["n"], p=t["p_value"], lpd=lpd, ev=json.dumps(ev),
            action="Beden tablosunu mobilde alt sayfa olarak aç; 'Sepete ekle' butonu sabit kalsın."))
        if verbose:
            print("finding1", {k: t[k] for k in ("p_value", "passed")}, t["a"], t["b"], "lpd", lpd)

        # 2) triko: quick exits on product page
        r2 = {"cohort": {"ad_id": AD3}, "condition": {"page_prefix": "/products/triko"},
              "outcome": {"exit_within_s": 15}}
        a = q.filters_from_rule(r2, base)
        b = base.with_(exclude_ad_id=AD3)
        rb = dict(r2, condition={"page_prefix": "/products/"})
        t = q.compare_cohorts(r2, a, b, rule_b=rb)
        lpd = min(by[AD3]["lost_per_day"] or 0, (by[AD3]["lost_per_day"] or 0) * q.lost_share(r2, base.with_(ad_id=AD3)))
        ev = q.evidence(r2, a, 5)
        out.append(_insert(
            c, site=SITE, ad_id=AD3, title="Triko reklamından gelenler ürün sayfasını birkaç saniyede terk ediyor",
            detail=(f"Bu reklamdan ürün sayfasına gelenlerin %{_pct(t['a']['rate'])}'i 15 saniye içinde ayrılıyor; "
                    f"diğer reklamlarda bu oran %{_pct(t['b']['rate'])}. Reklamda %30 indirim yazıyor, sayfada %20 görünüyor."),
            step_key="product", device=None, rule=json.dumps(r2), rate_ad=t["a"]["rate"], n_ad=t["a"]["n"],
            rate_cmp=t["b"]["rate"], n_cmp=t["b"]["n"], p=t["p_value"], lpd=lpd, ev=json.dumps(ev),
            action="Reklamdaki indirim oranını sayfayla eşitle (%30 ↔ %20)."))
        if verbose:
            print("finding2", {k: t[k] for k in ("p_value", "passed")}, t["a"], t["b"], "lpd", lpd)

        # 3) desktop Safari checkout js_error
        r3 = {"cohort": {"device": "desktop", "browser": "Safari"}, "condition": {"has_event": "begin_checkout"},
              "outcome": {"not_event": "purchase"}}
        a = q.filters_from_rule(r3, base)
        b = base.with_(device="desktop", exclude_browser="Safari")
        t = q.compare_cohorts(r3, a, b)
        # unit consistent with lost_money: post-click spend wasted on the excess non-buying sessions
        cps = sum(r["spend"] for r in rows) / max(1, sum(r["sessions"] for r in rows))
        lost_orders_day = max(0.0, (t["a"]["rate"] - t["b"]["rate"]) * t["a"]["n"]) / base.days
        ev = q.evidence(r3, a, 5, key_event="js_error")
        out.append(_insert(
            c, site=SITE, ad_id=None, title="Masaüstü Safari'de ödeme sayfasında JavaScript hatası satışı engelliyor",
            detail=(f"Ödemeye geçen masaüstü Safari ziyaretçilerinin %{_pct(t['a']['positive_rate'])}'i satın alıyor; "
                    f"diğer masaüstü tarayıcılarda bu oran %{_pct(t['b']['positive_rate'])}. Bu oturumlarda /checkout "
                    f"sayfasında js_error kaydı var."),
            step_key="checkout", device="desktop", rule=json.dumps(r3), rate_ad=t["a"]["positive_rate"],
            n_ad=t["a"]["n"], rate_cmp=t["b"]["positive_rate"], n_cmp=t["b"]["n"], p=t["p_value"],
            lpd=round(lost_orders_day * cps, 2), ev=json.dumps(ev),
            action="Ödeme sayfasındaki JS hatasını düzelt."))
        if verbose:
            print("finding3", {k: t[k] for k in ("p_value", "passed")}, t["a"], t["b"])
    return out
