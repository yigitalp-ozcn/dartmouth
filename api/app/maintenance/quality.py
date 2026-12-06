"""Visitor quality inside the API process (contracts/metrics.md, "Visitor quality score"): every minute the sessions that
became 60 seconds old; once a day every eligible site is retrained (promoted only by the contract's rule) and the active
model's drift is checked (alert `quality_drift`).

  python -m app.maintenance.quality              score pending sessions now
  python -m app.maintenance.quality --train      retrain every eligible site (optionally --site=<id>)
"""
import asyncio
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from ..db import fetchall
from ..query import alerts, quality

log = logging.getLogger("postclick.quality")
FIRST_DELAY_S = 45
INTERVAL_S = 60
NIGHTLY_S = 24 * 3600


def training_sites(now: datetime) -> list[str]:
    """Sites with closed sessions in the training window (the eligibility check itself is in `quality.train`)."""
    return [r["site_id"] for r in fetchall(
        "SELECT DISTINCT site_id FROM sessions WHERE started_at >= %s ORDER BY site_id",
        (now - timedelta(days=quality.TRAIN_DAYS),))]


def nightly(now: datetime | None = None, site: str | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    out = {}
    for s in ([site] if site else training_sites(now)):
        try:
            r = quality.train(s, now)
            out[s] = r["result"]
            if r["result"] != "not_eligible":
                log.info("quality model for %s: %s", s, r["result"])
            alerts.store(s, quality.check_drift(s, now), now)
        except Exception:
            log.exception("quality training failed for %s", s)
            out[s] = "error"
    return out


async def _loop():
    await asyncio.sleep(FIRST_DELAY_S)
    last_full = time.monotonic()   # the first nightly run waits a day: startup stays light
    while True:
        try:
            n = await asyncio.to_thread(quality.score_pending)
            if n:
                log.info("quality scored %s sessions", n)
            if time.monotonic() - last_full >= NIGHTLY_S:
                await asyncio.to_thread(nightly)
                last_full = time.monotonic()
        except Exception:
            log.exception("quality scoring failed")
        await asyncio.sleep(INTERVAL_S)


def start() -> asyncio.Task | None:
    if os.getenv("QUALITY_DISABLED", "") in ("1", "true", "yes"):
        return None
    return asyncio.create_task(_loop(), name="quality")


def main(argv: list[str]) -> None:
    site = next((a.split("=", 1)[1] for a in argv if a.startswith("--site=")), None)
    if "--train" in argv:
        print(nightly(site=site))
    else:
        print(f"{quality.score_pending()} sessions scored")


if __name__ == "__main__":
    main(sys.argv[1:])
