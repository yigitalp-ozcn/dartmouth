"""Visitor quality score (contracts/metrics.md, "Visitor quality score").

A 0-1 estimate, made from the first 60 seconds of a session (cut at the first goal event), of whether the session reaches
the primary goal. Basit mod is a fixed rule table (model_version 0); Öğrenen mod is a scikit-learn model per site, trained
on the site's own sessions and promoted only when it beats the active one on a time-split test window."""
import logging
import math
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from ..config import DATA_DIR
from ..db import conn, fetchall, fetchone
from .core import DEFAULT_TZ, LOW_DATA_MIN, countable, primary_goal

log = logging.getLogger("postclick.quality")
UTC = timezone.utc

WINDOW_S = 60                  # the feature window: the first 60 seconds (or up to the first goal event)
CLOSE_AFTER = timedelta(minutes=30)
TRAIN_DAYS = 90
LEARN_MIN_SESSIONS = 1000
LEARN_MIN_GOALS = 50
TEST_SHARE = 0.2
MIN_AUC = 0.60                 # the first model must reach this test AUC
AUC_GAIN = 0.01                # a new model must beat the active AUC by this much (and not have a worse Brier)
ISOTONIC_MIN_GOALS = 200
RESCORE_DAYS = 35
HISTORY = 30
QUALIFIED_MIN = {"simple": 0.50, "learned": 0.20}
DRIFT_DAYS = 7
DRIFT_MIN_SESSIONS = 300
SIMPLE_BASE = 10

PRODUCT_PREFIXES = ("/products/", "/product/", "/urun/", "/p/", "/pricing", "/fiyat")
FRUSTRATION_TYPES = ("rage_click", "dead_click", "js_error", "api_error", "slow_load")
CLICK_TYPES = ("click", "rage_click", "dead_click")
# the tracker's own types and the standard commerce events: everything else is a custom event of the site
BUILTIN = {"page_view", "click", "rage_click", "dead_click", "scroll", "js_error", "api_error", "slow_load", "form_start",
           "form_submit", "form_abandon", "view_item", "add_to_cart", "begin_checkout", "add_payment_info", "purchase", "pixel_event"}
LANDINGS = ("home", "product", "blog", "cart", "other")
SOURCES = ("meta", "google", "organic_social", "referral", "email", "direct")
SOURCE_LABELS = {"meta": "Meta", "google": "Google", "organic_social": "Organik sosyal", "referral": "Yönlendiren site",
                 "email": "E-posta", "direct": "Doğrudan"}
LANDING_LABELS = {"home": "ana sayfa", "product": "ürün sayfası", "blog": "blog", "cart": "sepet / ödeme",
                  "other": "diğer sayfa"}

# the one feature definition: key, label (Turkish, shown in the panel and to the agent), group, definition
FEATURES: list[dict] = [
    {"key": "pages", "label": "Sayfa sayısı", "group": "behaviour", "definition": "İlk 60 saniyedeki sayfa görüntüleme (en çok 10)"},
    {"key": "max_scroll", "label": "Kaydırma derinliği", "group": "behaviour", "definition": "Ulaşılan en derin kaydırma eşiği (%0–100)"},
    {"key": "product_view", "label": "Ürün / fiyat sayfası gördü", "group": "behaviour", "definition": "view_item olayı ya da bir ürün / fiyat sayfası"},
    {"key": "custom_events", "label": "Özel olay", "group": "behaviour", "definition": "Sitenin kendi olayları (ör. beden tablosu), en çok 10"},
    {"key": "add_to_cart", "label": "Sepete ekledi", "group": "behaviour", "definition": "add_to_cart olayı"},
    {"key": "form_start", "label": "Form doldurmaya başladı", "group": "behaviour", "definition": "form_start olayı"},
    {"key": "clicks", "label": "Tıklama sayısı", "group": "behaviour", "definition": "Tıklamalar (en çok 30)"},
    {"key": "frustration", "label": "Sorun işareti", "group": "behaviour", "definition": "Öfke / ölü tıklama, JS / API hatası, yavaş yükleme (en çok 10)"},
    {"key": "first_interaction_s", "label": "İlk etkileşime kadar geçen süre", "group": "behaviour", "definition": "İlk tıklama ya da kaydırmaya kadar saniye (hiç yoksa 60)"},
    {"key": "device_mobile", "label": "Cihaz: mobil", "group": "context", "definition": "Oturum mobil cihazda"},
    {"key": "device_tablet", "label": "Cihaz: tablet", "group": "context", "definition": "Oturum tablette"},
    {"key": "in_app_browser", "label": "Uygulama içi tarayıcı", "group": "context", "definition": "Facebook / Instagram uygulama içi tarayıcısı"},
    *({"key": f"landing_{k}", "label": f"Giriş sayfası: {LANDING_LABELS[k]}", "group": "context",
       "definition": "Oturumun açıldığı sayfanın grubu"} for k in LANDINGS),
    *({"key": f"source_{k}", "label": f"Kaynak: {SOURCE_LABELS[k]}", "group": "context",
       "definition": "Oturumun kaynağı"} for k in SOURCES),
    {"key": "hour_sin", "label": "Günün saati", "group": "context", "definition": "Başlangıç saati (site saat dilimi), çember üzerinde"},
    {"key": "hour_cos", "label": "Günün saati", "group": "context", "definition": "Başlangıç saati (site saat dilimi), çember üzerinde"},
    {"key": "returning", "label": "Geri gelen ziyaretçi", "group": "context", "definition": "Daha önce oturumu var (yalnızca kalıcı kimlik modunda)"},
]
FEATURE_KEYS = [f["key"] for f in FEATURES]
LABELS = {f["key"]: f["label"] for f in FEATURES}
# one-hot / flag features explain a score only when present (a "not from Meta" reason reads badly)
PRESENT_ONLY = {k for k in FEATURE_KEYS if k.startswith(("device_", "landing_", "source_"))} | {"in_app_browser"}
NO_REASON = {"hour_sin", "hour_cos"}

# Basit mod: (key, label, points); the reason feature is the key (no_interaction explains through first_interaction_s)
SIMPLE_RULES = [
    ("product_view", "Ürün ya da fiyat sayfası gördü", 15),
    ("max_scroll", "Sayfanın en az yarısını kaydırdı", 10),
    ("custom_events", "Özel bir olay tetikledi (ör. beden tablosu)", 10),
    ("pages", "2 ya da daha çok sayfa gezdi", 10),
    ("form_start", "Form doldurmaya başladı", 10),
    ("add_to_cart", "Sepete ekledi", 35),
    ("returning", "Geri gelen ziyaretçi", 10),
    ("first_interaction_s", "İlk 60 saniyede hiç tıklamadı ya da kaydırmadı", -10),
    ("frustration", "Her sorun işareti (en çok −30)", -10),
]


def landing_group(path: str | None) -> str:
    p = path or "/"
    if p == "/":
        return "home"
    if p.startswith(PRODUCT_PREFIXES):
        return "product"
    if p.startswith("/blog"):
        return "blog"
    if p.startswith(("/cart", "/checkout")):
        return "cart"
    return "other"


def _ts(v) -> datetime:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(v).replace("Z", "+00:00"))


def is_goal_event(e: dict, goal: dict | None) -> bool:
    if not goal:
        return False
    if goal["kind"] == "page":
        return e["type"] == "page_view" and (e.get("path") or "").startswith(goal["match"])
    return e["type"] == goal["match"]


def window(events: list[dict], started_at, goal: dict | None) -> list[dict]:
    """The session's events from its start up to 60 s, cut before the first goal event (no leakage)."""
    start = _ts(started_at)
    end = start + timedelta(seconds=WINDOW_S)
    out = []
    for e in sorted(events, key=lambda e: _ts(e["ts"])):
        if _ts(e["ts"]) >= end or is_goal_event(e, goal):
            break
        out.append(e)
    return out


def features(session: dict, events: list[dict], goal: dict | None, returning: bool, tz: str | None) -> dict[str, float]:
    """session: device, in_app_browser, landing_path, source, started_at. Events are the whole session (cut here)."""
    w = window(events, session["started_at"], goal)
    start = _ts(session["started_at"])
    types = [e["type"] for e in w]
    paths = [e.get("path") or "" for e in w if e["type"] == "page_view"]
    scrolls = [int(e.get("scroll_pct") or 0) for e in w if e["type"] == "scroll"]
    first = next(((_ts(e["ts"]) - start).total_seconds() for e in w if e["type"] in CLICK_TYPES + ("scroll",)), None)
    hour = start.astimezone(ZoneInfo(tz or DEFAULT_TZ))
    h = hour.hour + hour.minute / 60
    device = session.get("device") or "desktop"
    landing = landing_group(session.get("landing_path"))
    source = session.get("source") if session.get("source") in SOURCES else "direct"
    f = {
        "pages": float(min(10, len(paths))),
        "max_scroll": float(max([0] + [s for s in scrolls if s in (25, 50, 75, 100)] or [0])),
        "product_view": float("view_item" in types or any(p.startswith(PRODUCT_PREFIXES) for p in paths)),
        "custom_events": float(min(10, sum(1 for t in types if t not in BUILTIN))),
        "add_to_cart": float("add_to_cart" in types),
        "form_start": float("form_start" in types),
        "clicks": float(min(30, sum(1 for t in types if t in CLICK_TYPES))),
        "frustration": float(min(10, sum(1 for t in types if t in FRUSTRATION_TYPES))),
        "first_interaction_s": float(round(min(WINDOW_S, max(0.0, first)), 1) if first is not None else WINDOW_S),
        "device_mobile": float(device == "mobile"),
        "device_tablet": float(device == "tablet"),
        "in_app_browser": float(bool(session.get("in_app_browser"))),
        **{f"landing_{k}": float(landing == k) for k in LANDINGS},
        **{f"source_{k}": float(source == k) for k in SOURCES},
        "hour_sin": round(math.sin(2 * math.pi * h / 24), 4),
        "hour_cos": round(math.cos(2 * math.pi * h / 24), 4),
        "returning": float(bool(returning)),
    }
    return f


# ---------------- Basit mod ----------------
def simple_score(f: dict[str, float]) -> tuple[float, list[dict]]:
    hits: list[tuple[str, int, float]] = []   # (feature, points, value)
    if f["product_view"]:
        hits.append(("product_view", 15, 1))
    if f["max_scroll"] >= 50:
        hits.append(("max_scroll", 10, f["max_scroll"]))
    if f["custom_events"]:
        hits.append(("custom_events", 10, f["custom_events"]))
    if f["pages"] >= 2:
        hits.append(("pages", 10, f["pages"]))
    if f["form_start"]:
        hits.append(("form_start", 10, 1))
    if f["add_to_cart"]:
        hits.append(("add_to_cart", 35, 1))
    if f["returning"]:
        hits.append(("returning", 10, 1))
    if f["first_interaction_s"] >= WINDOW_S and not f["clicks"] and not f["max_scroll"]:
        hits.append(("first_interaction_s", -10, f["first_interaction_s"]))
    if f["frustration"]:
        hits.append(("frustration", -int(min(30, 10 * f["frustration"])), f["frustration"]))
    pts = max(0, min(100, SIMPLE_BASE + sum(p for _, p, _ in hits)))
    top = sorted(hits, key=lambda h: (-abs(h[1]), FEATURE_KEYS.index(h[0])))[:3]
    return round(pts / 100, 4), [{"feature": k, "direction": "+" if p > 0 else "−", "value": v} for k, p, v in top]


# ---------------- data ----------------
def _consent_persistent(site: str) -> bool:
    r = fetchone("SELECT consent_mode FROM sites WHERE id=%s", (site,))
    return (r or {}).get("consent_mode", "persistent") == "persistent"


def _site_tz(site: str) -> str:
    r = fetchone("SELECT timezone FROM sites WHERE id=%s", (site,))
    return (r or {}).get("timezone") or DEFAULT_TZ


_SESSION_COLS = ("s.id, s.site_id, s.visitor_id, s.started_at, s.ended_at, s.device, s.in_app_browser, s.landing_path, "
                 "s.source")
_RETURNING = ("EXISTS (SELECT 1 FROM sessions p WHERE p.site_id=s.site_id AND p.visitor_id=s.visitor_id "
              "AND p.started_at < s.started_at AND p.id <> s.id)")


def _window_events(c, ids: list[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {i: [] for i in ids}
    for r in c.execute("SELECT e.session_id, e.type, e.ts, e.path, e.scroll_pct FROM events e JOIN sessions s ON "
                       "s.id=e.session_id WHERE e.session_id = ANY(%(i)s) AND e.type <> 'pixel_event' AND e.ts < s.started_at + make_interval(secs => %(w)s) "
                       "ORDER BY e.session_id, e.ts, e.id", {"i": ids, "w": WINDOW_S}).fetchall():
        out[r["session_id"]].append(r)
    return out


def _vectors(c, rows: list[dict], goal: dict | None, persistent: bool, tz: str) -> list[dict[str, float]]:
    evs = _window_events(c, [r["id"] for r in rows])
    return [features(r, evs[r["id"]], goal, persistent and r["returning"], tz) for r in rows]


def _matrix(vecs: list[dict], keys: list[str]):
    import numpy as np
    return np.array([[v.get(k, 0.0) for k in keys] for v in vecs], dtype=float)


# ---------------- Öğrenen mod: models ----------------
def _artifact_path(site: str, version: int) -> Path:
    return DATA_DIR / "models" / site / f"{version}.joblib"


_CACHE: dict[tuple[str, int], dict] = {}
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def _lock(site: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(site, threading.Lock())


def active_model(site: str) -> dict | None:
    return fetchone("SELECT * FROM quality_models WHERE site_id=%s AND active", (site,))


def load_model(site: str, row: dict | None = None) -> dict | None:
    """The active model's bundle {version, kind, keys, model, explainer, medians} or None (Basit mod)."""
    row = row or active_model(site)
    if not row or not row.get("artifact"):
        return None
    key = (site, row["version"])
    if key not in _CACHE:
        import joblib
        p = Path(row["artifact"])
        if not p.exists():
            log.warning("quality model artifact missing: %s", p)
            return None
        _CACHE[key] = joblib.load(p)
    return _CACHE[key]


def _predict(bundle: dict, X):
    return bundle["model"].predict_proba(X)[:, 1]


def _explain(bundle: dict, X, vecs: list[dict]) -> list[list[dict]]:
    """Three strongest present features per row: logistic = coef × standardised value; boosting = occlusion (the change
    in probability when the feature is set to its training median)."""
    import numpy as np
    keys = bundle["keys"]
    usable = [j for j, k in enumerate(keys) if k not in NO_REASON]
    if bundle["kind"] == "logistic":
        pipe = bundle["explainer"]
        Z = pipe.named_steps["scale"].transform(X)
        contrib = Z * pipe.named_steps["clf"].coef_[0]
    else:
        base = _predict(bundle, X)
        n, m = X.shape
        rows = np.repeat(X, len(usable), axis=0)
        for i, j in enumerate(usable):
            rows[i::len(usable), j] = bundle["medians"][j]
        occl = _predict(bundle, rows).reshape(n, len(usable))
        contrib = np.zeros((n, m))
        contrib[:, usable] = base[:, None] - occl
    out = []
    for i, v in enumerate(vecs):
        cands = [(abs(contrib[i, j]), j) for j in usable
                 if contrib[i, j] != 0 and not (keys[j] in PRESENT_ONLY and not v.get(keys[j]))]
        cands.sort(key=lambda t: (-t[0], t[1]))
        out.append([{"feature": keys[j], "direction": "+" if contrib[i, j] > 0 else "−", "value": v.get(keys[j])}
                    for _, j in cands[:3]])
    return out


def score_vectors(site: str, vecs: list[dict], bundle: dict | None = None, use_model: bool = True) -> list[tuple]:
    """[(score, model_version, reasons)] for feature vectors, with the active model or Basit mod."""
    bundle = bundle if bundle is not None else (load_model(site) if use_model else None)
    if not bundle:
        return [(sc, 0, why) for sc, why in (simple_score(v) for v in vecs)]
    X = _matrix(vecs, bundle["keys"])
    p = _predict(bundle, X)
    reasons = _explain(bundle, X, vecs)
    return [(round(float(p[i]), 4), bundle["version"], reasons[i]) for i in range(len(vecs))]


# ---------------- scoring sessions ----------------
def score_sessions(where_sql: str, params: dict, batch: int = 1000, now: datetime | None = None,
                   site: str | None = None) -> int:
    """Score countable sessions matching `where_sql` (alias s) that are at least 60 s old. Returns the number written."""
    now = now or datetime.now(UTC)
    params = {**params, "ripe": now - timedelta(seconds=WINDOW_S), "lim": batch}
    done = 0
    goals: dict[str, dict | None] = {}
    meta: dict[str, tuple[bool, str]] = {}
    last = ""
    while True:
        with conn() as c:
            rows = c.execute(f"SELECT {_SESSION_COLS}, {_RETURNING} AS returning FROM sessions s WHERE {where_sql} "
                             f"AND {countable('s')} AND s.started_at <= %(ripe)s AND s.id > %(after)s "
                             f"{'AND s.site_id=%(site)s' if site else ''} ORDER BY s.id LIMIT %(lim)s",
                             {**params, "after": last, "site": site}).fetchall()
            if not rows:
                return done
            by_site: dict[str, list[dict]] = {}
            for r in rows:
                by_site.setdefault(r["site_id"], []).append(r)
            writes = []
            reached: dict[str, list] = {}
            for st, rs in by_site.items():
                if st not in goals:
                    goals[st] = primary_goal(st)
                    meta[st] = (_consent_persistent(st), _site_tz(st))
                vecs = _vectors(c, rs, goals[st], *meta[st])
                for r, (sc, ver, why) in zip(rs, score_vectors(st, vecs)):
                    writes.append((sc, ver, Jsonb(why), now, r["id"]))
                    if sc is not None and sc >= QUALIFIED_MIN["simple" if ver == 0 else "learned"]:
                        reached.setdefault(st, []).append(
                            (r["id"], sc, ver, r["started_at"] + timedelta(seconds=WINDOW_S)))
            with c.cursor() as cur:
                cur.executemany("UPDATE sessions SET quality_score=%s, quality_model_version=%s, quality_reasons=%s, "
                                "quality_at=%s WHERE id=%s", writes)
            from ..meta import capi   # the qualified visit event (metrics.md); only when the site turned it on
            for st, items in reached.items():
                capi.enqueue_quality(st, [i for i in items if i[3] > now - timedelta(days=7)])
            done += len(rows)
            last = rows[-1]["id"]


def score_site(site: str, now: datetime | None = None, rescore: bool = True) -> dict:
    """Seed / setup: score every session of the site with the active model (or Basit mod), then train."""
    n = score_sessions("TRUE", {}, now=now, site=site)
    return {"scored": n, **{k: v for k, v in train(site, now, rescore=rescore).items() if k == "result"}}


def score_pending(now: datetime | None = None, batch: int = 1000) -> int:
    return score_sessions("s.quality_at IS NULL", {}, batch, now)


def rescore_recent(site: str, days: int = RESCORE_DAYS, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    return score_sessions("s.started_at >= %(since)s", {"since": now - timedelta(days=days)}, now=now, site=site)


def qualified_sql(a: str = "s") -> str:
    """SQL boolean: the session is a qualified visitor (the threshold of the mode that scored it)."""
    return (f"({a}.quality_score >= CASE WHEN {a}.quality_model_version = 0 THEN {QUALIFIED_MIN['simple']} "
            f"ELSE {QUALIFIED_MIN['learned']} END)")


def mode_of(version: int | None) -> str | None:
    return None if version is None else ("simple" if version == 0 else "learned")


def qualified(score, version) -> bool | None:
    if score is None or version is None:
        return None
    return float(score) >= QUALIFIED_MIN[mode_of(version)]


def reasons_out(reasons: list | None) -> list[dict]:
    return [{**r, "label": LABELS.get(r.get("feature"), r.get("feature"))} for r in (reasons or [])]


def session_quality(r: dict) -> dict | None:
    if r.get("quality_score") is None:
        return None
    v = r.get("quality_model_version")
    return {"score": float(r["quality_score"]), "mode": mode_of(v), "model_version": v,
            "qualified": qualified(r["quality_score"], v), "reasons": reasons_out(r.get("quality_reasons"))}


# ---------------- training ----------------
def progress(site: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    params: dict = {"s": site, "since": now - timedelta(days=TRAIN_DAYS), "closed": now - CLOSE_AFTER}
    from .core import goal_sql
    g = goal_sql(primary_goal(site), params)
    r = fetchone(f"SELECT count(*) AS n, count(*) FILTER (WHERE {g}) AS goals FROM sessions s WHERE s.site_id=%(s)s "
                 f"AND {countable('s')} AND s.started_at >= %(since)s AND s.ended_at < %(closed)s", params)
    n, goals = int(r["n"]), int(r["goals"])
    return {"sessions": n, "goals": goals, "min_sessions": LEARN_MIN_SESSIONS, "min_goals": LEARN_MIN_GOALS,
            "missing_sessions": max(0, LEARN_MIN_SESSIONS - n), "missing_goals": max(0, LEARN_MIN_GOALS - goals),
            "eligible": n >= LEARN_MIN_SESSIONS and goals >= LEARN_MIN_GOALS}


def _dataset(site: str, now: datetime) -> tuple[list[dict], list[dict], list[int]]:
    params: dict = {"s": site, "since": now - timedelta(days=TRAIN_DAYS), "closed": now - CLOSE_AFTER}
    from .core import goal_sql
    goal = primary_goal(site)
    g = goal_sql(goal, params)
    with conn() as c:
        rows = c.execute(f"SELECT {_SESSION_COLS}, {_RETURNING} AS returning, ({g}) AS y FROM sessions s "
                         f"WHERE s.site_id=%(s)s AND {countable('s')} AND s.started_at >= %(since)s "
                         f"AND s.ended_at < %(closed)s ORDER BY s.started_at, s.id", params).fetchall()
        vecs = []
        for i in range(0, len(rows), 2000):
            vecs += _vectors(c, rows[i:i + 2000], goal, _consent_persistent(site), _site_tz(site))
    return rows, vecs, [int(r["y"]) for r in rows]


def evaluate(y, p) -> dict:
    from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
    import numpy as np
    y, p = np.asarray(y), np.asarray(p, dtype=float)
    two = len(set(y.tolist())) == 2
    cal = []
    for b in range(10):
        lo, hi = b / 10, (b + 1) / 10
        m = (p >= lo) & ((p < hi) if b < 9 else (p <= hi))
        n = int(m.sum())
        cal.append({"bin": b, "lo": lo, "hi": hi, "sessions": n,
                    "predicted": round(float(p[m].mean()), 4) if n else None,
                    "observed": round(float(y[m].mean()), 4) if n else None})
    return {"auc": round(float(roc_auc_score(y, p)), 4) if two else None,
            "pr_auc": round(float(average_precision_score(y, p)), 4) if two else None,
            "brier": round(float(brier_score_loss(y, p)), 4), "base_rate": round(float(y.mean()), 4) if len(y) else None,
            "calibration": cal}


def _better(a: dict, b: dict) -> bool:
    """Candidate a beats b: lower test Brier; ties on Brier go to the higher AUC."""
    if a["brier"] != b["brier"]:
        return a["brier"] < b["brier"]
    return (a["auc"] or 0) > (b["auc"] or 0)


def _fit(kind: str, X, y, n_goals: int):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    method = "isotonic" if n_goals >= ISOTONIC_MIN_GOALS else "sigmoid"
    if kind == "logistic":
        base = lambda: Pipeline([("scale", StandardScaler()), ("clf", LogisticRegression(C=1.0, max_iter=2000))])
    else:
        base = lambda: HistGradientBoostingClassifier(max_iter=200, learning_rate=0.06, max_leaf_nodes=15,
                                                      min_samples_leaf=40, l2_regularization=1.0, random_state=0)
    model = CalibratedClassifierCV(base(), method=method, cv=3).fit(X, y)
    explainer = base().fit(X, y) if kind == "logistic" else None
    return model, explainer


def _importances(kind: str, bundle: dict, Xte, yte) -> list[dict]:
    import numpy as np
    keys = bundle["keys"]
    if kind == "logistic":
        imp = np.abs(bundle["explainer"].named_steps["clf"].coef_[0])
    else:
        from sklearn.inspection import permutation_importance
        if len(set(np.asarray(yte).tolist())) < 2:
            return []
        imp = permutation_importance(bundle["model"], Xte, yte, scoring="roc_auc", n_repeats=5,
                                     random_state=0).importances_mean
    # the two hour features are one feature for people
    merged: dict[str, float] = {}
    for k, v in zip(keys, imp):
        kk = "hour_sin" if k in ("hour_sin", "hour_cos") else k
        merged[kk] = merged.get(kk, 0.0) + float(max(0.0, v))
    ranked = sorted(merged.items(), key=lambda t: -t[1])
    return [{"feature": k, "importance": round(v, 4)} for k, v in ranked if v > 0][:12]


def _is_sample(site: str) -> bool:
    r = fetchone("SELECT is_sample FROM sites WHERE id=%s", (site,))
    return bool((r or {}).get("is_sample"))


def train(site: str, now: datetime | None = None, rescore: bool = True) -> dict:
    """Train both candidates on a time split and promote by the contract's rule. Returns {result, model, progress}."""
    now = now or datetime.now(UTC)
    with _lock(site):
        prog = progress(site, now)
        if not prog["eligible"]:
            return {"result": "not_eligible", "model": None, "progress": prog}
        import joblib
        import numpy as np
        rows, vecs, y = _dataset(site, now)
        X, Y = _matrix(vecs, FEATURE_KEYS), np.array(y)
        cut = int(len(rows) * (1 - TEST_SHARE))
        Xtr, ytr, Xte, yte = X[:cut], Y[:cut], X[cut:], Y[cut:]
        n_goals = int(ytr.sum())
        cands: dict[str, dict] = {}
        bundles: dict[str, dict] = {}
        for kind in ("logistic", "boosting"):
            if len(set(ytr.tolist())) < 2:
                break
            model, explainer = _fit(kind, Xtr, ytr, n_goals)
            b = {"kind": kind, "keys": list(FEATURE_KEYS), "model": model, "explainer": explainer,
                 "medians": np.median(Xtr, axis=0).tolist()}
            bundles[kind] = b
            cands[kind] = evaluate(yte, _predict(b, Xte))
        prev = active_model(site)
        ver = int((fetchone("SELECT coalesce(max(version),0)+1 AS v FROM quality_models WHERE site_id=%s", (site,)) or {})["v"])
        row = {"site_id": site, "version": ver, "created_at": now, "train_sessions": int(cut),
               "train_goals": n_goals, "test_sessions": int(len(rows) - cut), "test_goals": int(yte.sum()),
               "data_from": rows[0]["started_at"], "test_from": rows[cut]["started_at"] if cut < len(rows) else None,
               "data_to": rows[-1]["started_at"], "candidates": {k: {kk: vv for kk, vv in v.items() if kk != "calibration"}
                                                                 for k, v in cands.items()},
               "is_sample": _is_sample(site), "active_metrics": None, "importances": [], "kind": None, "metrics": {}}
        if not cands:
            row.update(decision="rejected", reason="Eğitim kümesinde hem hedefe ulaşan hem ulaşmayan oturum yok.")
        else:
            kind = min(cands, key=lambda k: (cands[k]["brier"], -(cands[k]["auc"] or 0)))
            m = cands[kind]
            row.update(kind=kind, metrics=m)
            bundle = {**bundles[kind], "version": ver}
            row["importances"] = _importances(kind, bundle, Xte, yte)
            old = load_model(site, prev) if prev else None
            if prev and old:
                Xo = _matrix(vecs[cut:], old["keys"])
                am = evaluate(yte, _predict(old, Xo))
                row["active_metrics"] = {**{k: v for k, v in am.items() if k != "calibration"}, "version": prev["version"]}
                ok = (m["auc"] or 0) >= (am["auc"] or 0) + AUC_GAIN and m["brier"] <= am["brier"]
                reason = (f"Yeni model etkin modelden iyi: AUC {m['auc']} ≥ {am['auc']} + {AUC_GAIN}, Brier {m['brier']} ≤ {am['brier']}."
                          if ok else
                          f"Etkin model (sürüm {prev['version']}) kaldı: yeni AUC {m['auc']}, etkin {am['auc']} (en az {AUC_GAIN} artış gerekir); "
                          f"yeni Brier {m['brier']}, etkin {am['brier']}.")
            else:
                ok = (m["auc"] or 0) >= MIN_AUC
                reason = (f"İlk model: test AUC {m['auc']} ≥ {MIN_AUC}." if ok else
                          f"Test AUC {m['auc']} < {MIN_AUC}: model yeterince ayırt etmiyor, Basit mod sürüyor.")
            row.update(decision="accepted" if ok else "rejected", reason=reason)
            if ok:
                path = _artifact_path(site, ver)
                path.parent.mkdir(parents=True, exist_ok=True)
                joblib.dump(bundle, path)
                row["artifact"] = str(path)
                _CACHE[(site, ver)] = bundle
        accepted = row["decision"] == "accepted"
        cols = ["site_id", "version", "created_at", "kind", "train_sessions", "train_goals", "test_sessions", "test_goals",
                "data_from", "test_from", "data_to", "metrics", "candidates", "active_metrics", "importances", "decision",
                "reason", "is_sample", "artifact"]
        vals = [Jsonb(row.get(k)) if k in ("metrics", "candidates", "active_metrics", "importances") and row.get(k) is not None
                else row.get(k) for k in cols]
        with conn() as c:
            if accepted:
                c.execute("UPDATE quality_models SET active=false WHERE site_id=%s AND active", (site,))
            c.execute(f"INSERT INTO quality_models ({', '.join(cols)}, active) VALUES ({', '.join(['%s'] * len(cols))}, %s)",
                      [*vals, accepted])
        if accepted and rescore:
            rescore_recent(site, now=now)
        saved = fetchone("SELECT * FROM quality_models WHERE site_id=%s AND version=%s", (site, ver))
        return {"result": row["decision"], "model": model_out(saved), "progress": prog}


# ---------------- drift ----------------
def check_drift(site: str, now: datetime | None = None) -> list[dict]:
    """Alert when the active model's expected goals on the last 7 days miss the actual goals (metrics.md)."""
    now = now or datetime.now(UTC)
    prev = active_model(site)
    if not prev:
        return []
    params: dict = {"s": site, "since": now - timedelta(days=DRIFT_DAYS), "closed": now - CLOSE_AFTER, "v": prev["version"]}
    from .core import goal_sql
    g = goal_sql(primary_goal(site), params)
    r = fetchone(f"SELECT count(*) AS n, coalesce(sum(s.quality_score),0) AS expected, count(*) FILTER (WHERE {g}) AS actual "
                 f"FROM sessions s WHERE s.site_id=%(s)s AND {countable('s')} AND s.started_at >= %(since)s "
                 f"AND s.ended_at < %(closed)s AND s.quality_model_version=%(v)s", params)
    n, exp, act = int(r["n"]), float(r["expected"]), int(r["actual"])
    if not drifted(n, exp, act):
        return []
    return [{"kind": "quality_drift", "key": str(prev["version"]), "bucket": now.date().isoformat(),
             "data": {"model_version": prev["version"], "sessions": n, "expected_goals": round(exp, 1),
                      "actual_goals": act, "days": DRIFT_DAYS}}]


def drifted(n: int, expected: float, actual: int) -> bool:
    if n < DRIFT_MIN_SESSIONS or expected <= 0:
        return False
    gap = abs(actual - expected)
    return gap > 3 * math.sqrt(expected) and gap > 0.3 * expected


# ---------------- output ----------------
def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def model_out(r: dict | None) -> dict | None:
    if not r:
        return None
    return {"version": r["version"], "created_at": _iso(r["created_at"]), "kind": r["kind"],
            "train_sessions": r["train_sessions"], "train_goals": r["train_goals"], "test_sessions": r["test_sessions"],
            "test_goals": r["test_goals"], "data_from": _iso(r.get("data_from")), "test_from": _iso(r.get("test_from")),
            "data_to": _iso(r.get("data_to")), "metrics": r["metrics"] or {}, "candidates": r["candidates"] or {},
            "active_metrics": r.get("active_metrics"),
            "importances": [{**i, "label": LABELS.get(i["feature"], i["feature"]) if i["feature"] != "hour_sin" else "Günün saati"}
                            for i in (r["importances"] or [])],
            "active": r["active"], "decision": r["decision"], "reason": r["reason"], "is_sample": r["is_sample"]}


def model_info(site: str, now: datetime | None = None) -> dict:
    act = active_model(site)
    hist = fetchall("SELECT * FROM quality_models WHERE site_id=%s ORDER BY version DESC LIMIT %s", (site, HISTORY))
    mode = "learned" if act and load_model(site, act) else "simple"
    return {"mode": mode, "qualified_min": QUALIFIED_MIN[mode], "qualified_mins": QUALIFIED_MIN,
            "active": model_out(act), "history": [model_out(h) for h in hist], "progress": progress(site, now),
            "features": [f for f in FEATURES if f["key"] != "hour_cos"],
            "simple_rules": [{"key": k, "label": lab, "points": p} for k, lab, p in SIMPLE_RULES],
            "simple_base": SIMPLE_BASE, "is_sample": _is_sample(site), "low_data_min": LOW_DATA_MIN}


def ad_quality(where_sql: str, params: dict) -> list[dict]:
    """Per ad (last touch): scored sessions, qualified, average score. `where_sql` filters sessions (alias s)."""
    return fetchall(f"SELECT s.ad_id AS ad, count(s.quality_score) AS scored, count(*) FILTER (WHERE {qualified_sql('s')}) "
                    f"AS qualified, avg(s.quality_score) AS avg FROM sessions s WHERE {where_sql} GROUP BY s.ad_id", params)


def audience(f, ad_id: str | None = None) -> dict:
    """Per ad (last touch) in the period: scored sessions, average quality and qualified share; with `ad_id` that ad vs
    the other ads' sessions (two-proportion z-test on the qualified share). Used by the agent (get_audience_quality)."""
    from .cohort import z_test
    from .core import where
    f = f.resolved()
    params: dict = {}
    w = where(f, params, skip=("ad_id",))
    rows = ad_quality(f"{w} AND NULLIF(s.ad_id,'') IS NOT NULL", params)
    ads = []
    for r in rows:
        n = int(r["scored"])
        ads.append({"ad_id": r["ad"], "scored": n, "qualified": int(r["qualified"]),
                    "avg_quality": round(float(r["avg"]), 4) if r["avg"] is not None else None,
                    "qualified_share": round(r["qualified"] / n, 4) if n else None, "low_data": n < LOW_DATA_MIN})
    ads.sort(key=lambda a: (-a["scored"], a["ad_id"]))
    info = model_info(f.site)
    out = {"mode": info["mode"], "model_version": (info["active"] or {}).get("version"),
           "qualified_min": info["qualified_min"], "ads": ads,
           "model": None if not info["active"] else {k: info["active"]["metrics"].get(k) for k in ("auc", "pr_auc", "brier", "base_rate")},
           "top_features": [i["label"] for i in (info["active"] or {}).get("importances", [])[:5]],
           "is_sample": info["is_sample"], "progress": info["progress"]}
    if ad_id:
        a = next((x for x in ads if x["ad_id"] == ad_id), None)
        others = [x for x in ads if x["ad_id"] != ad_id]
        on, oq = sum(x["scored"] for x in others), sum(x["qualified"] for x in others)
        cmp = {"ad": a, "others": {"scored": on, "qualified": oq, "qualified_share": round(oq / on, 4) if on else None,
                                   "low_data": on < LOW_DATA_MIN}}
        if a and a["scored"] and on:
            _, p = z_test(a["qualified"], a["scored"], oq, on)
            cmp["p"] = round(p, 4)
            cmp["significant"] = bool(p < 0.05 and a["scored"] >= LOW_DATA_MIN and on >= LOW_DATA_MIN)
        out["comparison"] = cmp
    return out
