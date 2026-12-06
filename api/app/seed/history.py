"""90-day history extras for the sample site (contracts/sample-scenario.md, "90-day history").

The sample quality model gets a weekly training history: the sample site's model rows are replaced, then the model is
trained as of every week of the history (each run sees only the data up to its day, like the weekly job would have),
before the seed's usual training as of now. Accepted and rejected versions both stay, with their reasons."""
from datetime import datetime, timedelta

from ..db import conn
from .gen import SITE

TRAIN_FROM_DAYS = 63
TRAIN_EVERY_DAYS = 7


def train_history(now: datetime) -> list[dict]:
    from ..query import quality
    with conn() as c:
        c.execute("DELETE FROM quality_models WHERE site_id=%s", (SITE,))
    out = []
    for off in range(TRAIN_FROM_DAYS, 0, -TRAIN_EVERY_DAYS):
        at = now - timedelta(days=off)
        r = quality.train(SITE, at, rescore=False)
        out.append({"as_of": at.date().isoformat(), "result": r["result"]})
    return out
