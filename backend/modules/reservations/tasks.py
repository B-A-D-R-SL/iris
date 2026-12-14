# AI contribution: 50% or more AI-generated
"""Periodic closure of expired pickup windows (US-46)."""

import logging

from asgiref.sync import async_to_sync
from django.utils import timezone
from procrastinate.contrib.django import app

from modules.reservations.services import close_expired_pickups

logger = logging.getLogger(__name__)

TASK_NAME = "reservations.close_expired_pickups"
EXPIRY_QUEUE = "reservation-expiry"
EXPIRY_JOB_RETENTION_HOURS = 7 * 24


@app.periodic(cron="*/15 * * * *")
@app.task(name=TASK_NAME, queue=EXPIRY_QUEUE, lock=TASK_NAME, queueing_lock=TASK_NAME)
def close_pickup_windows(timestamp: int) -> None:
    """Sweep through the time the worker runs, including any missed intervals."""
    no_shows, closed = close_expired_pickups(now=timezone.now())
    if no_shows or closed:
        logger.info("pickup_windows_closed", extra={"event": "pickup_windows_closed"})


@app.periodic(cron="0 3 * * *")
@app.task(name="reservations.cleanup_pickup_expiry_jobs", queue=EXPIRY_QUEUE)
def cleanup_pickup_expiry_jobs(timestamp: int) -> None:
    """Keep a week's expiry job history for diagnosing worker failures."""
    async_to_sync(app.job_manager.delete_old_jobs)(
        nb_hours=EXPIRY_JOB_RETENTION_HOURS,
        queue=EXPIRY_QUEUE,
        include_failed=True,
        include_cancelled=True,
        include_aborted=True,
    )
