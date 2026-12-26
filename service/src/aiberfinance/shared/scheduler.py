"""The service's scheduler: runs a job every day at its hour, on the service's clock."""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, time, timedelta

# How often it looks at the clock. It looks, rather than sleeping until the hour, so a
# machine that was suspended or a clock put right never makes it miss or repeat one.
LOOK_EVERY_SECONDS = 20.0
# A job due further off than this was set by a clock that was ahead and has been put right.
# The hour over a day is for one put back a little just after a job ran: it does not repeat.
_FURTHEST = timedelta(days=1, hours=1)
_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class DailyJob:
    name: str  # for the log
    at: time  # in the clock's own zone
    run: Callable[[], object]


@asynccontextmanager
async def scheduled(
    jobs: Sequence[DailyJob], now: Callable[[], datetime], look_every: float
) -> AsyncIterator[None]:
    """Runs the jobs while the service is up. A job is lost when its hour
    passes with the service down."""
    tasks = [asyncio.create_task(_run_daily(job, now, look_every)) for job in jobs]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _run_daily(
    job: DailyJob, now: Callable[[], datetime], look_every: float
) -> None:
    due = _next(job.at, now())
    while True:
        await asyncio.sleep(look_every)
        moment = now()
        if due - moment > _FURTHEST:
            due = _next(job.at, moment)
        if moment < due:
            continue
        due = _next(job.at, moment)
        try:
            # In a thread, so the service answers meanwhile.
            await asyncio.to_thread(job.run)
        except Exception:
            _log.exception("The %s failed", job.name)


def _next(at: time, after: datetime) -> datetime:
    today = datetime.combine(after.date(), at, tzinfo=after.tzinfo)
    return today if today > after else today + timedelta(days=1)
