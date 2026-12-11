"""Run the weekly report job once (for an external cron): python -m app.jobs.weekly_reports"""

import asyncio

from app.database.connection import dispose_engine, get_session_factory
from app.modules.analytics.weekly import run_weekly_reports


async def _main() -> None:
    count = await run_weekly_reports(get_session_factory())
    print(f"Prepared weekly reports for {count} business(es).")
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_main())
