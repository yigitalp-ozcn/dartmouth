"""The panel (web/lib/copy.ts) and the API (app/query/labels.py) must share one label list."""
import re
from pathlib import Path

from app.query import labels

COPY = (Path(__file__).resolve().parents[2] / "web" / "lib" / "copy.ts").read_text(encoding="utf-8")


def _object(name: str) -> dict[str, str]:
    m = re.search(rf"export const {name}\b[^=]*=\s*\{{(.*?)\}}", COPY, re.S)
    assert m, name
    return dict(re.findall(r'(\w+):\s*"([^"]*)"', m.group(1)))


def test_missing_dimension_labels_match():
    assert _object("MISSING_DIMENSION") == {"ad": labels.NO_AD, "campaign": labels.NO_CAMPAIGN, "source": labels.UNKNOWN}


def test_source_labels_match():
    ts = _object("SOURCE_LABELS")
    assert ts and ts == labels.SOURCE_LABELS
