"""Spike alerts inside the API process (contracts/metrics.md, "Spike alerts"): every 10 minutes for each site with recent
events; the daily ad-loss check once per site and day.

  python -m app.maintenance.alerts [--site=<id>]   check now
"""
import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from ..db import fetchall
from ..query import alerts

log = logging.getLogger("postclick.alerts")
FIRST_DELAY_S = 90
INTERVAL_S = 600
_daily_done: dict[str, str] = {}   # site -> UTC date of its last ad-loss check


def active_sites(now: datetime) -> list[str]:
    return [r["site_id"] for r in fetchall(
        "SELECT DISTINCT site_id FROM sessions WHERE ended_at > %s ORDER BY site_id", (now - timedelta(days=8),))]


def run_once(now: datetime | None = None, site: str | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    n = 0
    for s in ([site] if site else active_sites(now)):
        today = now.date().isoformat()
        daily = _daily_done.get(s) != today
        try:
            n += alerts.check_site(s, now, daily=daily)
            if daily:
                _daily_done[s] = today
        except Exception:
            log.exception("alert check failed for %s", s)
    return n


async def _loop():
    await asyncio.sleep(FIRST_DELAY_S)
    while True:
        try:
            n = await asyncio.to_thread(run_once)
            if n:
                log.info("alerts created: %s", n)
        except Exception:
            log.exception("alert loop failed")
        await asyncio.sleep(INTERVAL_S)


def start() -> asyncio.Task | None:
    if os.getenv("ALERTS_DISABLED", "") in ("1", "true", "yes"):
        return None
    return asyncio.create_task(_loop(), name="alerts")


if __name__ == "__main__":
    site_arg = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--site=")), None)
    print(f"{run_once(site=site_arg)} alerts created")
