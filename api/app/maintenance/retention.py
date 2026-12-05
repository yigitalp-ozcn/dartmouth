"""Daily retention cleanup (contracts/metrics.md, "Retention"): runs inside the API process once a day, and on demand.

  python -m app.maintenance.retention            dry run: what each site's periods would delete now
  python -m app.maintenance.retention --apply    delete it (privacy_log gets one row per site that lost data)
"""
import asyncio
import logging
import os
import sys

from ..query import privacy

log = logging.getLogger("postclick.retention")
FIRST_DELAY_S = 300
INTERVAL_S = 24 * 3600


async def _loop():
    await asyncio.sleep(FIRST_DELAY_S)
    while True:
        try:
            done = await asyncio.to_thread(privacy.apply_retention_all)
            gone = {s: n for s, n in done.items() if n["sessions"] or n["recordings"]}
            if gone:
                log.info("retention deleted %s", gone)
        except Exception:
            log.exception("retention cleanup failed")
        await asyncio.sleep(INTERVAL_S)


def start() -> asyncio.Task | None:
    if os.getenv("RETENTION_DISABLED", "") in ("1", "true", "yes"):
        return None
    return asyncio.create_task(_loop(), name="retention")


def main(argv: list[str]) -> None:
    from ..db import fetchall
    apply = "--apply" in argv
    for r in fetchall("SELECT id FROM sites ORDER BY id"):
        print(r["id"], privacy.apply_retention(r["id"]) if apply else privacy.retention_preview(r["id"]))


if __name__ == "__main__":
    main(sys.argv[1:])
