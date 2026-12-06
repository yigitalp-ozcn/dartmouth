"""Frustration scoring inside the API process (contracts/metrics.md, "Frustration score"): every 5 minutes the closed,
unscored (or changed) sessions; once a day the sessions of the last 35 days again, so a weight change reaches them.

  python -m app.maintenance.frustration            score pending sessions now
  python -m app.maintenance.frustration --recent   rescore the last 35 days
  python -m app.maintenance.frustration --all      rescore every session (optionally --site=<id>)
"""
import asyncio
import logging
import os
import sys
import time

from ..query import frustration

log = logging.getLogger("postclick.frustration")
FIRST_DELAY_S = 60
INTERVAL_S = 300
NIGHTLY_S = 24 * 3600


async def _loop():
    await asyncio.sleep(FIRST_DELAY_S)
    last_full = 0.0
    while True:
        try:
            if time.monotonic() - last_full >= NIGHTLY_S:
                n = await asyncio.to_thread(frustration.rescore_recent)
                last_full = time.monotonic()
                log.info("frustration rescored %s sessions", n)
            else:
                n = await asyncio.to_thread(frustration.score_pending)
                if n:
                    log.info("frustration scored %s sessions", n)
        except Exception:
            log.exception("frustration scoring failed")
        await asyncio.sleep(INTERVAL_S)


def start() -> asyncio.Task | None:
    if os.getenv("FRUSTRATION_DISABLED", "") in ("1", "true", "yes"):
        return None
    return asyncio.create_task(_loop(), name="frustration")


def main(argv: list[str]) -> None:
    site = next((a.split("=", 1)[1] for a in argv if a.startswith("--site=")), None)
    if "--all" in argv:
        n = frustration.rescore_all(site)
    elif "--recent" in argv:
        n = frustration.rescore_recent(site=site)
    else:
        n = frustration.score_pending()
    print(f"{n} sessions scored")


if __name__ == "__main__":
    main(sys.argv[1:])
