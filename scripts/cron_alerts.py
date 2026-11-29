"""APScheduler cron: nightly mandi fetch + morning price/rain alert checks."""
from __future__ import annotations

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


async def run_nightly_fetch() -> None:
    """Run the Agmarknet data fetch."""
    logger.info("=== Nightly Agmarknet fetch ===")
    from fetch_mandi_data import run_fetch
    await run_fetch()


async def run_alert_checks() -> None:
    """Check all active alerts and trigger outbound calls if conditions met."""
    logger.info("=== Morning alert check ===")
    from app.database import get_db
    from app.services.alert_service import check_and_trigger_alerts
    db = await get_db()
    await check_and_trigger_alerts(db)


def main() -> None:
    scheduler = AsyncIOScheduler()

    # Nightly mandi fetch: 23:00 IST = 17:30 UTC
    scheduler.add_job(
        run_nightly_fetch,
        CronTrigger(hour=17, minute=30, timezone="UTC"),
        id="nightly_mandi_fetch",
        name="Nightly Agmarknet Fetch",
        misfire_grace_time=3600,
    )

    # Morning alert check: 06:00 IST = 00:30 UTC
    scheduler.add_job(
        run_alert_checks,
        CronTrigger(hour=0, minute=30, timezone="UTC"),
        id="morning_alert_check",
        name="Morning Price+Rain Alert Check",
        misfire_grace_time=1800,
    )

    scheduler.start()
    logger.info("APScheduler started. Jobs: %s", [j.name for j in scheduler.get_jobs()])

    loop = asyncio.get_event_loop()
    try:
        loop.run_forever()
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        logger.info("Scheduler stopped")


if __name__ == "__main__":
    main()
