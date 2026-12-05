"""Hourly Meta sync for sites that have a token. Never raises on startup."""
import logging

log = logging.getLogger("meta")
_sched = None


def _tick() -> None:
    from . import sync
    for site in sync.sites_with_token():
        if site == "demo":
            continue  # seed data stays
        try:
            sync.sync_site(site)
        except Exception as e:  # noqa: BLE001
            log.warning("meta sync failed for %s: %s", site, e)


def start() -> None:
    global _sched
    if _sched is not None:
        return
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        _sched = BackgroundScheduler(daemon=True)
        _sched.add_job(_tick, "interval", hours=1, id="meta_sync", max_instances=1, coalesce=True)
        _sched.start()
    except Exception as e:  # noqa: BLE001
        log.warning("meta scheduler not started: %s", e)
