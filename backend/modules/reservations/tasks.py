# AI contribution: 50% or more AI-generated
"""US-58: catch up open pickup reminders using the current execution time."""

import logging

from procrastinate.contrib.django import app

from modules.reservations import services

logger = logging.getLogger(__name__)


class PickupReminderFailure(RuntimeError):
    """Only a safe code may escape into worker diagnostics."""


# Infrastructure polling cadence; delivery retry delays remain in the RuleSet.
@app.periodic(cron="* * * * *")
@app.task(
    name="reservations.send_pickup_reminders",
    queue="pickup-reminders",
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
