"""Crawl -> site profile (api.md, "Onboarding"): name, purpose sentence, category, audience, key pages, suggested
goal, detected platforms. The model writes the words when LLM_API_KEY is set; code validates them and the
rule-based profile is the fallback (no key, provider error, invalid answer). Page text goes through redact_text."""
import json
import re
from datetime import datetime, timezone

from ..agent.redact import redact_text

CATEGORIES = {"ecommerce": "E-ticaret", "lead_gen": "Talep toplama", "content": "İçerik / blog", "saas": "Yazılım (SaaS)",
              "other": "Diğer"}
# suggested goal key -> goal row (name, kind, match): the events the tracker or track() sends
GOALS = {"purchase": ("Satın alma", "event", "purchase"), "add_to_cart": ("Sepete ekleme", "event", "add_to_cart"),
         "begin_checkout": ("Ödemeye geçme", "event", "begin_checkout"),
         "form_submit": ("Form gönderimi", "event", "form_submit")}
PLATFORM_NAMES = {"shopify": "Shopify", "wordpress": "WordPress", "gtm": "Google Tag Manager"}
_SPLIT = re.compile(r"\s+[|–—\-:·]\s+")


def _name(home: dict, host: str) -> str:
    if home.get("site_name"):
        return home["site_name"].strip()[:80]
    parts = [p.strip() for p in _SPLIT.split(home.get("title") or "") if p.strip()]
    return (parts[0] if parts else host)[:80]  # "Marka | Slogan": the brand comes first


def _signals(pages: list[dict]) -> dict:
    types = {t for p in pages for t in p["jsonld_types"]}
    return {"prices": any(p["prices"] for p in pages) or "Offer" in types,
            "cart": any(p["cart"] for p in pages), "checkout": any(p["checkout"] for p in pages),
            "products": bool(types & {"Product", "ProductGroup", "Offer"}),
            "forms": sum(p["forms"] for p in pages), "articles": bool(types & {"Article", "BlogPosting", "NewsArticle"}),
            "software": "SoftwareApplication" in types}


def rules_profile(crawl: dict, host: str) -> dict:
    pages = crawl["pages"]
    home = pages[0]
    s = _signals(pages)
    if (s["prices"] or s["products"]) and (s["cart"] or s["checkout"]):
        cat, goal = "ecommerce", "purchase"
    elif s["software"]:
        cat, goal = "saas", "form_submit"
    elif s["forms"]:
        cat, goal = "lead_gen", "form_submit"
    elif s["articles"]:
        cat, goal = "content", "form_submit"
    else:
        cat, goal = "other", "form_submit"
    name = _name(home, host)
    desc = (home.get("description") or "").strip()
    purpose = (f"{name}: {desc}" if desc else
               {"ecommerce": f"{name} ürünlerini çevrimiçi satan bir e-ticaret sitesi.",
                "lead_gen": f"{name}, ziyaretçilerden form ile talep toplayan bir site.",
                "saas": f"{name}, bir yazılım ürününü tanıtan ve kayıt toplayan bir site.",
                "content": f"{name}, içerik ve blog yazıları yayınlayan bir site.",
                "other": f"{name} sitesi."}[cat])
    return {"name": name, "purpose": purpose[:300], "category": cat, "audience": None, "suggested_goal": goal}


PROMPT = """Bir web sitesinin birkaç sayfasından çıkarılmış özet aşağıda. Sitenin ne olduğunu belirle.
Yalnızca şu JSON nesnesini yaz, başka hiçbir şey yazma:
{{"name": "<marka/site adı>", "purpose": "<sitenin ana amacı, Türkçe, en fazla 2 cümle>",
 "category": "ecommerce|lead_gen|content|saas|other", "audience": "<hedef kitle, Türkçe, kısa>",
 "suggested_goal": "purchase|add_to_cart|begin_checkout|form_submit"}}
Kurallar: ürün satıyorsa category=ecommerce ve suggested_goal=purchase; form ile talep/randevu/teklif topluyorsa
lead_gen ve form_submit. Sayfalarda olmayan bir şey uydurma.

Sinyaller: {signals}
Sayfalar:
{pages}"""


def _digest(crawl: dict) -> str:
    out = []
    for p in crawl["pages"]:
        out.append(json.dumps({"path": p["path"], "title": p["title"], "description": p["description"],
                               "headings": p["headings"][:6], "text": p["text"][:500]}, ensure_ascii=False))
    return redact_text("\n".join(out))[:6000]


def _parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group())
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def model_profile(crawl: dict) -> dict | None:
    """The model's profile, or None (agent off, provider error, invalid answer)."""
    from ..agent import model as M
    if not M.configured():
        return None
    try:
        msg = M.build_model().invoke(PROMPT.format(signals=json.dumps(_signals(crawl["pages"])), pages=_digest(crawl)))
    except Exception:  # noqa: BLE001 - network, auth, provider: fall back to rules
        return None
    content = msg.content if isinstance(msg.content, str) else "".join(
        c.get("text", "") if isinstance(c, dict) else str(c) for c in msg.content)
    obj = _parse_json(content)
    if not obj or obj.get("category") not in CATEGORIES or obj.get("suggested_goal") not in GOALS:
        return None
    purpose = str(obj.get("purpose") or "").strip()
    if not purpose:
        return None
    return {"name": str(obj.get("name") or "").strip()[:80] or None, "purpose": purpose[:300],
            "category": obj["category"], "audience": (str(obj.get("audience") or "").strip()[:160] or None),
            "suggested_goal": obj["suggested_goal"]}


def build_profile(crawl: dict, host: str) -> dict:
    rules = rules_profile(crawl, host)
    llm = model_profile(crawl)
    core = {**rules, **{k: v for k, v in (llm or {}).items() if v}} if llm else rules
    pages = crawl["pages"]
    home = pages[0]
    key_pages = [{"path": p["path"], "title": p["title"]} for p in pages[1:]][:5]
    platforms = sorted({x for p in pages for x in p["platforms"]})
    g = GOALS[core["suggested_goal"]]
    return {**core, "category_label": CATEGORIES[core["category"]],
            "suggested_goal_label": g[0], "key_pages": key_pages,
            "platforms": platforms, "platform_labels": [PLATFORM_NAMES[x] for x in platforms],
            "tracker_installed": any(p["tracker"] for p in pages), "lang": home.get("lang"),
            "pages_read": len(pages), "source": "model" if llm else "rules",
            "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": None}


def failed_profile(host: str, code: str) -> dict:
    """The crawl could not read the start page: the owner fills the card by hand."""
    return {"name": host, "purpose": "", "category": "other", "category_label": CATEGORIES["other"], "audience": None,
            "suggested_goal": "form_submit", "suggested_goal_label": GOALS["form_submit"][0], "key_pages": [],
            "platforms": [], "platform_labels": [], "tracker_installed": False, "lang": None, "pages_read": 0,
            "source": "rules", "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": code}
