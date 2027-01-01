"""
SmartSkuli ARQ Background Worker (Redis).

Run locally once Redis is up via `docker compose up -d`:
    cd backend && uv run arq app.worker.WorkerSettings

Runs a 1-minute cron job scanning all active schools in their local timezones for lessons
starting within the configured reminder lead window (default 15 minutes).
"""

import logging
from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.modules.timetables.reminders import dispatch_upcoming_lesson_reminders

logger = logging.getLogger("smartskuli.worker")


async def run_lesson_reminders_cron(_ctx: dict[str, Any]) -> dict[str, int]:
    async with async_session_factory() as db:
        summary = await dispatch_upcoming_lesson_reminders(db)
        await db.commit()
    if summary.reminders_sent:
        logger.info(
            "Dispatched %d lesson reminder(s) (%d notifications)",
            summary.reminders_sent,
            summary.notifications_created,
        )
    return summary.model_dump()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    cron_jobs = [
        # Run every minute (at second 0) to dispatch upcoming lesson reminders
        cron(run_lesson_reminders_cron, second=0),
    ]
