# AI contribution: 50% or more AI-generated
"""US-58: catch up open pickup reminders using the current execution time."""

import logging

from asgiref.sync import async_to_sync
from procrastinate.contrib.django import app

from modules.reservations import services
from modules.rules import queries as rule_queries

logger = logging.getLogger(__name__)
PICKUP_REMINDER_QUEUE = "pickup-reminders"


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
