"""Conversions API sender inside the API process (contracts/metrics.md, "Meta Pixel and Conversions API"): every 10 s
the due outbox rows are resolved, built and sent (a sample site only previews them).

  python -m app.maintenance.capi [--site=<id>]   process due rows now (no settle wait)
"""
import asyncio
import logging
import os
import sys

from ..meta import capi

log = logging.getLogger("postclick.capi")
FIRST_DELAY_S = 20
INTERVAL_S = 10


async def _loop():
    await asyncio.sleep(FIRST_DELAY_S)
    while True:
        try:
            out = await asyncio.to_thread(capi.process_due)
            if any(out.values()):
                log.info("capi: %s", out)
        except Exception:
            log.exception("capi worker failed")
        await asyncio.sleep(INTERVAL_S)


def start() -> asyncio.Task | None:
    if os.getenv("CAPI_DISABLED", "") in ("1", "true", "yes"):
        return None
    return asyncio.create_task(_loop(), name="capi")


def main(argv: list[str]) -> None:
    site = next((a.split("=", 1)[1] for a in argv if a.startswith("--site=")), None)
    print(capi.process_due(site=site, settle_s=0))


if __name__ == "__main__":
    main(sys.argv[1:])
