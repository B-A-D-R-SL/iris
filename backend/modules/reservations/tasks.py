# AI contribution: 50% or more AI-generated
"""Scheduled pickup reminders and pickup window expiry (US-58 and US-46)."""

import logging

from asgiref.sync import async_to_sync
from django.utils import timezone
from procrastinate.contrib.django import app

from modules.reservations import services
from modules.rules import queries as rule_queries

logger = logging.getLogger(__name__)

PICKUP_REMINDER_QUEUE = "pickup-reminders"
TASK_NAME = "reservations.close_expired_pickups"
EXPIRY_QUEUE = "reservation-expiry"
EXPIRY_JOB_RETENTION_HOURS = 7 * 24


class PickupReminderFailure(RuntimeError):
    """Only a safe code may escape into worker diagnostics."""


# Infrastructure polling cadence; delivery retry delays remain in the RuleSet.
@app.periodic(cron="* * * * *")
@app.task(
    name="reservations.send_pickup_reminders",
    queue=PICKUP_REMINDER_QUEUE,
    queueing_lock="reservations.send_pickup_reminders",
)
def send_pickup_reminders(timestamp: int) -> None:
    """Never use a delayed periodic timestamp to send an already expired reminder."""
    try:
        services.queue_pickup_reminders()
    except Exception:  # noqa: BLE001 - driver errors may expose private values.
        logger.error(
            "pickup_reminders_failed", extra={"event": "pickup_reminders_failed"}
        )
        raise PickupReminderFailure("pickup_reminders_unavailable") from None


@app.periodic(cron="0 * * * *")
@app.task(
    name="reservations.cleanup_pickup_reminder_jobs",
    queue=PICKUP_REMINDER_QUEUE,
    queueing_lock="reservations.cleanup_pickup_reminder_jobs",
)
def cleanup_pickup_reminder_jobs(timestamp: int) -> None:
    """BR-NOTIF-004: reservations owns retention of its scan and cleanup jobs."""
    try:
        policy = rule_queries.notification_policy()
        async_to_sync(app.job_manager.delete_old_jobs)(
            nb_hours=policy["job_retention_hours"],
            queue=PICKUP_REMINDER_QUEUE,
            include_failed=True,
            include_cancelled=True,
            include_aborted=True,
        )
    except Exception:  # noqa: BLE001 - queue diagnostics can contain payloads.
        logger.error(
            "pickup_reminder_cleanup_failed",
            extra={
                "event": "pickup_reminder_cleanup_failed",
                "queue": PICKUP_REMINDER_QUEUE,
            },
        )
        raise PickupReminderFailure("pickup_reminder_cleanup_unavailable") from None


@app.periodic(cron="*/15 * * * *")
@app.task(name=TASK_NAME, queue=EXPIRY_QUEUE, lock=TASK_NAME, queueing_lock=TASK_NAME)
def close_pickup_windows(timestamp: int) -> None:
    """Sweep through the time the worker runs, including any missed intervals."""
    no_shows, closed = services.close_expired_pickups(now=timezone.now())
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
