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
TRACKER_JS = Path(os.getenv("TRACKER_JS", str(ROOT / "tracker" / "dist" / "t.js")))

DATA_DIR.mkdir(parents=True, exist_ok=True)
