import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]  # repo root (dartmouth/)
load_dotenv(ROOT / ".env")  # single settings file for the whole repo (see .env.example)
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres@127.0.0.1:65200/postclick")
_data = Path(os.getenv("DATA_DIR", str(ROOT / "data")))
DATA_DIR = _data if _data.is_absolute() else (ROOT / _data).resolve()
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", "http://localhost:3000")
WEB_ORIGINS = os.getenv("WEB_ORIGINS", "http://localhost:3000").split(",")
DEMO_STORE_DIR = Path(os.getenv("DEMO_STORE_DIR", str(ROOT / "demo-store")))
# Accept localhost / 127.0.0.1 page hosts for every site (development and tests only; api.md "Site boundary").
COLLECT_ALLOW_LOCALHOST = os.getenv("COLLECT_ALLOW_LOCALHOST", "") in ("1", "true", "yes")
# Create the sample site 'demo' (Lina Studio) on startup. Off by default: a fresh install starts empty and opens the
# onboarding; `python -m app.seed` still creates and fills the demo site on purpose.
ENABLE_DEMO_SITE = os.getenv("ENABLE_DEMO_SITE", "") in ("1", "true", "yes")
TRACKER_JS =Path(os.getenv("TRACKER_JS", str(ROOT / "tracker" / "dist" / "t.js")))

# Writers create their own directories. Importing settings must remain read-only (maintenance previews).

# ---------- panel access ----------
PANEL_PASSWORD = os.getenv("PANEL_PASSWORD", "")  # admin password: sees every site (empty = no admin login)
# Signs account sessions (e-mail/password users). Empty AUTH_SECRET and PANEL_PASSWORD = protection off
# (local development only).
AUTH_SECRET = os.getenv("AUTH_SECRET", "")
ENV = os.getenv("ENV", "").strip().lower()
COMMIT = os.getenv("SOURCE_COMMIT", "").strip() or "unknown"  # deployed git commit (Coolify sets SOURCE_COMMIT)


def is_production(env: str | None = None, public_url: str | None = None) -> bool:
    """ENV=production, or a public URL whose host is not a local one (api.md "Panel access")."""
    from urllib.parse import urlsplit
    env = ENV if env is None else env
    host = (urlsplit(PUBLIC_API_URL if public_url is None else public_url).hostname or "").lower()
    return env == "production" or host not in ("localhost", "127.0.0.1", "::1", "")


def check_panel_password(env: str | None = None, public_url: str | None = None, password: str | None = None,
                         secret: str | None = None) -> None:
    pw = PANEL_PASSWORD if password is None else password
    sec = AUTH_SECRET if secret is None else secret
    if is_production(env, public_url) and not (pw or sec):
        raise RuntimeError("AUTH_SECRET ve PANEL_PASSWORD boş: production ortamında panel korumasız açılamaz. "
                           "Coolify'da AUTH_SECRET (hesaplar) ve/veya PANEL_PASSWORD (yönetici) değişkenini ayarla "
                           "(yerel geliştirmede PUBLIC_API_URL localhost olmalı).")

# ---------- Meta (read-only, ads_read) ----------
META_APP_ID = os.getenv("META_APP_ID", "")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
META_CONFIG_ID = os.getenv("META_CONFIG_ID", "")
META_REDIRECT_URI = os.getenv("META_REDIRECT_URI", "") or PUBLIC_API_URL.rstrip("/") + "/api/meta/callback"
META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v23.0")
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")  # development fallback: skips OAuth
TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
META_SYNC_INTERVAL_MIN = int(os.getenv("META_SYNC_INTERVAL_MIN", "60") or 0)  # 0 = no automatic sync

# Investigation agent model (OpenAI-compatible, tool calling; default OpenRouter). Empty LLM_API_KEY = the
# agent is off (contracts/agent.md).
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "meta/muse-glimmer-30b")
LLM_VISION_MODEL = os.getenv("LLM_VISION_MODEL") or LLM_MODEL
