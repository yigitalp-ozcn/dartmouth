"""Hourly Meta sync inside the API process (there is no other scheduler). Overlap with a manual sync is
prevented by the per-site advisory lock; with several API workers each would try, and only one would run."""
import asyncio
import logging

from .. import config
from ..db import fetchone
from . import sync

log = logging.getLogger("postclick.meta")
FIRST_DELAY_S = 60


async def _loop(interval_s: float):
    await asyncio.sleep(FIRST_DELAY_S)
    while True:
        try:
            await asyncio.to_thread(fetchone, "DELETE FROM meta_oauth_states WHERE created_at < now() - interval "
                                              "'1 day' RETURNING 1")
            for site in await asyncio.to_thread(sync.due_sites):
                try:
                    await asyncio.to_thread(sync.sync_site, site)
                except sync.SyncSkipped:
                    pass
        except Exception:
            log.exception("scheduled meta sync failed")
        await asyncio.sleep(interval_s)


def start() -> asyncio.Task | None:
    if config.META_SYNC_INTERVAL_MIN <= 0:
        return None
    return asyncio.create_task(_loop(config.META_SYNC_INTERVAL_MIN * 60), name="meta-sync")
