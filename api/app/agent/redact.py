"""Redaction before the model (contracts/agent.md, "Privacy: what reaches the model").
Visitor data (timelines, click texts, paths, error messages, props) may carry personal data. Every tool output,
the screen context, the question and the history are masked here before they reach the LLM provider; the database
and the panel keep the raw values. Ids and names that belong to the advertiser or the system are left alone."""
import re
from urllib.parse import urlsplit

EMAIL = "[e-posta]"
PHONE = "[telefon]"
IBAN = "[iban]"
CARD = "[kart]"
TCKN = "[tc]"
IP = "[ip]"
TOKEN = "[anahtar]"
PATH_ID = ":id"
PLACEHOLDERS = (EMAIL, PHONE, IBAN, CARD, TCKN, IP, TOKEN, PATH_ID)

# keys whose values are advertiser / system ids or names: never masked (Meta ad ids are 15-18 digits)
ID_KEYS = frozenset({"ad_id", "id", "session_id", "finding_id", "evidence_sessions", "sample_session", "ad",
                     "ad_name", "name", "campaign_name", "rule"})

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TOKEN = re.compile(r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}")
_IBAN = re.compile(r"\bTR\d{2}(?: ?\d{4}){5} ?\d{2}\b", re.I)
_CARD = re.compile(r"(?<!\d)(?:\d{4}(?:[ -]\d{4}){3}|\d{4}[ -]\d{6}[ -]\d{5}|\d{16})(?!\d)")
_TCKN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
_PHONE = re.compile(
    r"(?<![\w+])(?:"
    r"\+90[ -]?\(?5\d{2}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}"   # +90 532 123 45 67
    r"|0[ -]?\(?5\d{2}\)?[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}"      # 0532 123 45 67, 05321234567
    r"|\(?5\d{2}\)?[ -]\d{3}[ -]\d{2}[ -]\d{2}"              # 532 123 45 67 (separators required)
    r"|\+\d{1,3}[ -]?\d(?:[ -]?\d){8,12}"                    # other international numbers
    r")(?!\d)")
_IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
_URL = re.compile(r"https?://[^\s'\"<>]+")
_PATH = re.compile(r"(?<![\w/:.])/[^\s'\"<>()]*")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_HEX = re.compile(r"[0-9a-f]{16,}", re.I)
_LONG_DIGITS = re.compile(r"\d{5,}")


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _tckn_ok(s: str) -> bool:
    d = [int(c) for c in s]
    return (sum(d[0:9:2]) * 7 - sum(d[1:8:2])) % 10 == d[9] and sum(d[:10]) % 10 == d[10]


def _card(m: re.Match) -> str:
    return CARD if _luhn(re.sub(r"\D", "", m.group())) else m.group()


def _tckn(m: re.Match) -> str:
    return TCKN if _tckn_ok(m.group()) else m.group()


def _segment(seg: str) -> str:
    if not seg or seg in PLACEHOLDERS:
        return seg
    if _EMAIL.search(seg):
        return _EMAIL.sub(EMAIL, seg)
    if _UUID.fullmatch(seg) or _HEX.fullmatch(seg):
        return PATH_ID
    return _LONG_DIGITS.sub(PATH_ID, seg)  # /siparis/123456 -> /siparis/:id, kazak-p-123456 -> kazak-p-:id


def redact_path(p: str) -> str:
    """Per path segment: e-mails, uuids, long hex and runs of 5+ digits become placeholders."""
    if not isinstance(p, str) or not p.startswith("/"):
        return p
    return "/".join(_segment(s) for s in p.split("/"))


def _url(m: re.Match) -> str:
    try:
        u = urlsplit(m.group())
    except ValueError:
        return m.group()
    out = f"{u.scheme}://{u.netloc}{redact_path(u.path or '')}"
    return out + (f"?{u.query}" if u.query else "")


def redact_text(s: str) -> str:
    """Mask personal data in free text: e-mail, phone, IBAN, card (Luhn), TC kimlik (checksum), IPv4, tokens,
    and ids inside URL / path segments. Money, percentages and dates are untouched."""
    if not isinstance(s, str) or not s:
        return s
    s = _EMAIL.sub(EMAIL, s)
    s = _TOKEN.sub(TOKEN, s)
    s = _IBAN.sub(IBAN, s)
    s = _URL.sub(_url, s)
    s = _PATH.sub(lambda m: redact_path(m.group()), s)
    s = _CARD.sub(_card, s)
    s = _TCKN.sub(_tckn, s)
    s = _PHONE.sub(PHONE, s)
    s = _IPV4.sub(IP, s)
    return s


def redact_obj(obj):
    """Recursively mask every string of a tool result, except values under ID_KEYS."""
    if isinstance(obj, str):
        return redact_text(obj)
    if isinstance(obj, dict):
        return {(redact_text(k) if isinstance(k, str) else k): (v if k in ID_KEYS else redact_obj(v))
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v) for v in obj]
    return obj


def unmask_prefix(p: str) -> str:
    """A path the model copied from masked output -> the prefix before the first placeholder."""
    if not isinstance(p, str):
        return p
    cut = [i for i in (p.find(ph) for ph in PLACEHOLDERS) if i >= 0]
    return p[:min(cut)] if cut else p


def is_masked(p: str) -> bool:
    return isinstance(p, str) and any(ph in p for ph in PLACEHOLDERS)
