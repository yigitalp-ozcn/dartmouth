"""Onboarding crawl (api.md, "Onboarding"): read a few public pages of the owner's site to learn what it is.
Outbound requests to a URL a user typed, so every hop is guarded: http(s) only, the host must resolve to public
addresses (private, loopback, link-local, reserved, multicast are refused) and every redirect is checked again.
Small budgets: 8 s per page, 1.5 MB per page, HTML only, at most 6 pages and 25 s in total. Standard library parser."""
import ipaddress
import json
import os
import re
import socket
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from .. import config

PAGE_TIMEOUT_S = 8.0
TOTAL_BUDGET_S = 25.0
MAX_BYTES = 1_500_000
MAX_PAGES = 6
MAX_REDIRECTS = 3
USER_AGENT = "PostclickBot/1.0 (+onboarding site check)"
LINK_HINTS = ("urun", "ürün", "product", "kategori", "category", "collection", "shop", "magaza", "mağaza", "store",
              "sepet", "cart", "basket", "odeme", "ödeme", "checkout", "iletisim", "iletişim", "contact",
              "hakkimizda", "hakkımızda", "about", "fiyat", "pricing", "teklif", "randevu", "blog")

_transport: httpx.BaseTransport | None = None  # tests inject httpx.MockTransport


class CrawlError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def resolve(host: str) -> list[str]:
    """IP addresses of a host (tests replace this)."""
    return list({ai[4][0] for ai in socket.getaddrinfo(host, None)})


def _origin(url: str) -> tuple[str, str, int] | None:
    u = urlparse(url or "")
    if u.scheme not in ("http", "https") or not u.hostname:
        return None
    return u.scheme, u.hostname.lower(), u.port or (443 if u.scheme == "https" else 80)


def _trusted_origins() -> set[tuple[str, str, int]]:
    """Our own origins (the demo store) may be private in development and in the compose network. Exact
    scheme + host + port, so trusting 'localhost:3000' never opens other local ports."""
    return {o for o in (_origin(config.PUBLIC_API_URL), _origin(os.getenv("STORE_URL", ""))) if o}


def check_url(url: str) -> str:
    """Raise CrawlError unless `url` is http(s) and its host resolves only to public addresses."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise CrawlError("bad_url", url[:80])
    host = u.hostname.lower()
    if _origin(url) in _trusted_origins():
        return url
    try:
        ips = [ipaddress.ip_address(h) for h in ([host] if _is_ip(host) else resolve(host))]
    except (socket.gaierror, UnicodeError, ValueError):
        raise CrawlError("dns", host)
    if not ips or not all(ip.is_global and not ip.is_multicast for ip in ips):
        raise CrawlError("blocked_host", host)
    return url


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def fetch(client: httpx.Client, url: str) -> tuple[str, str]:
    """(final url, html). Follows at most MAX_REDIRECTS redirects, re-checking every hop."""
    for _ in range(MAX_REDIRECTS + 1):
        check_url(url)
        with client.stream("GET", url) as r:
            if r.is_redirect and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            if r.status_code >= 400:
                raise CrawlError("http_status", str(r.status_code))
            ctype = r.headers.get("content-type", "")
            if "html" not in ctype.lower():
                raise CrawlError("not_html", ctype[:40])
            body = b""
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            return str(r.url), body[:MAX_BYTES].decode(r.encoding or "utf-8", errors="replace")
    raise CrawlError("too_many_redirects", url[:80])


class _Page(HTMLParser):
    """Title, meta tags, lang, headings, links, script sources, JSON-LD, forms and a visible-text sample."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.lang, self.meta = "", None, {}
        self.headings, self.links, self.scripts, self.jsonld = [], [], [], []
        self.forms, self.text = 0, []
        self._stack: list[str] = []
        self._link: dict | None = None
        self._jsonld = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html" and a.get("lang"):
            self.lang = a["lang"][:10]
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key and a.get("content"):
                self.meta[key] = a["content"][:300]
        elif tag == "a" and a.get("href"):
            self._link = {"href": a["href"], "text": ""}
        elif tag == "script":
            if a.get("src"):
                self.scripts.append(a["src"] + (" data-site" if "data-site" in a else ""))
            self._jsonld = a.get("type", "").lower() == "application/ld+json"
        elif tag == "form":
            self.forms += 1
        self._stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "a" and self._link is not None:
            self._link["text"] = " ".join(self._link["text"].split())[:80]
            self.links.append(self._link)
            self._link = None
        if tag == "script":
            self._jsonld = False
        while self._stack and self._stack.pop() != tag:
            pass

    def handle_data(self, data):
        cur = self._stack[-1] if self._stack else ""
        if self._jsonld:
            self.jsonld.append(data)
            return
        if cur in ("script", "style", "noscript"):
            return
        if cur == "title":
            self.title += data
        if cur in ("h1", "h2") and data.strip():
            self.headings.append(" ".join(data.split())[:120])
        if self._link is not None:
            self._link["text"] += data
        if data.strip() and sum(len(t) for t in self.text) < 4000:
            self.text.append(" ".join(data.split()))


_PRICE = re.compile(r"(₺\s?\d|\d[\d.,]*\s?(TL|₺|TRY)\b|[$€£]\s?\d)", re.I)
_CART = re.compile(r"\b(sepet|sepete ekle|cart|add to cart|basket)\b", re.I)
_CHECKOUT = re.compile(r"\b(ödeme|odeme|checkout|satın al|satin al|buy now)\b", re.I)
PLATFORMS = (("shopify", re.compile(r"cdn\.shopify\.com|Shopify\.theme|myshopify\.com", re.I)),
             ("wordpress", re.compile(r"wp-content|wp-includes|<meta[^>]+generator[^>]+WordPress", re.I)),
             ("gtm", re.compile(r"googletagmanager\.com/gtm\.js|GTM-[A-Z0-9]{4,}", re.I)))


def _jsonld_types(blobs: list[str]) -> list[str]:
    out = []

    def walk(x):
        if isinstance(x, dict):
            t = x.get("@type")
            for v in (t if isinstance(t, list) else [t]):
                if isinstance(v, str) and v not in out:
                    out.append(v)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for b in blobs:
        try:
            walk(json.loads(b))
        except ValueError:
            continue
    return out[:12]


def parse(url: str, html: str) -> dict:
    p = _Page()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001 - a broken page still gives what was parsed so far
        pass
    text = " ".join(p.text)
    return {"url": url, "path": urlparse(url).path or "/", "title": " ".join(p.title.split())[:160],
            "description": p.meta.get("description") or p.meta.get("og:description"),
            "site_name": p.meta.get("og:site_name"), "lang": p.lang, "headings": p.headings[:12],
            "links": p.links, "jsonld_types": _jsonld_types(p.jsonld), "forms": p.forms,
            "prices": bool(_PRICE.search(text)), "cart": bool(_CART.search(text)),
            "checkout": bool(_CHECKOUT.search(text)),
            "platforms": [name for name, rx in PLATFORMS if rx.search(html)],
            "tracker": any("/t.js" in s and "data-site" in s for s in p.scripts),
            "text": text[:1500]}


def _same_site(a: str, b: str) -> bool:
    ha, hb = (urlparse(x).hostname or "" for x in (a, b))
    return ha.removeprefix("www.") == hb.removeprefix("www.")


def pick_links(start: str, links: list[dict], limit: int = MAX_PAGES - 1) -> list[str]:
    """Same-site links under the start path, those that look like product/cart/contact pages first."""
    base = urlparse(start).path.rstrip("/")
    seen, scored = {start.rstrip("/")}, []
    for ln in links:
        href = ln["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        url = urljoin(start, href).split("#")[0]
        u = urlparse(url)
        if u.scheme not in ("http", "https") or not _same_site(start, url) or url.rstrip("/") in seen:
            continue
        if base and not u.path.startswith(base):
            continue
        if re.search(r"\.(jpg|jpeg|png|gif|svg|webp|pdf|zip|css|js)$", u.path, re.I):
            continue
        seen.add(url.rstrip("/"))
        hay = (u.path + " " + ln["text"]).lower()
        scored.append((-sum(h in hay for h in LINK_HINTS), len(scored), url))
    return [u for _, _, u in sorted(scored)[:limit]]


def crawl(url: str) -> dict:
    """Read the start page and up to 5 same-site pages. Raises CrawlError when the start page cannot be read."""
    t0 = time.monotonic()
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    with httpx.Client(transport=_transport, timeout=PAGE_TIMEOUT_S, follow_redirects=False, headers=headers) as c:
        final, html = fetch(c, url)
        home = parse(final, html)
        pages, errors = [home], []
        for link in pick_links(final, home["links"]):
            if time.monotonic() - t0 > TOTAL_BUDGET_S - PAGE_TIMEOUT_S:
                break
            try:
                pages.append(parse(*fetch(c, link)))
            except (CrawlError, httpx.HTTPError) as e:
                errors.append({"url": link, "error": getattr(e, "code", type(e).__name__)})
    return {"url": url, "final_url": final, "pages": pages, "errors": errors}
