# AI contribution: 50% or more AI-generated
"""Reservations owns reminder queue retention independently of email."""

import json
import logging
from collections.abc import Callable, Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from asgiref.sync import async_to_sync
from django.db import connection
from django.utils import timezone
from procrastinate.contrib.django import app
from procrastinate.jobs import Status

from iris.observability import JsonLogFormatter
from modules.notifications.tasks import DeliveryFailure, cleanup_email_jobs


def _cleanup() -> None:
    task = app.tasks.get("reservations.cleanup_pickup_reminder_jobs")
    assert task is not None, "Reservations must own cleanup of its private queue"
    task(timestamp=0)


@pytest.fixture
def enqueue() -> Iterator[Callable[..., int]]:
    job_ids: list[int] = []

    def enqueue_job(queue: str = "pickup-reminders") -> int:
        job_id = (
            app.tasks["reservations.send_pickup_reminders"]
            .configure(queue=queue, queueing_lock=f"test-reminder:{uuid4()}")
            .defer(timestamp=0)
        )
        job_ids.append(job_id)
        return job_id

    try:
        yield enqueue_job
    finally:
        # Django's transaction-test flush does not clear unmanaged job tables.
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM procrastinate_jobs WHERE id = ANY(%s)", [job_ids]
            )


def _finish(job_id: int, status: Status) -> None:
    async_to_sync(app.job_manager.finish_job_by_id_async)(
        job_id=job_id, status=status, delete_job=False
    )


def _age(job_ids: list[int]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE procrastinate_events SET at = %s WHERE job_id = ANY(%s)",
            [timezone.now() - timedelta(hours=25), job_ids],
        )


# rule: BR-NOTIF-004
@pytest.mark.django_db(transaction=True)
def test_reminder_cleanup_removes_only_old_terminal_jobs_in_its_queue(
    notification_rules: Any,
    enqueue: Callable[..., int],
) -> None:
    expired = []
    for status in (Status.SUCCEEDED, Status.FAILED, Status.ABORTED):
        job_id = enqueue()
        _finish(job_id, status)
        expired.append(job_id)
    cancelled = enqueue()
    app.job_manager.cancel_job_by_id(cancelled)
    expired.append(cancelled)
    pending, other = enqueue(), enqueue("email")
    _finish(other, Status.SUCCEEDED)
    _age([*expired, pending, other])
    recent = enqueue()
    _finish(recent, Status.FAILED)
    _cleanup()
    remaining = {job.id for job in app.job_manager.list_jobs()}
    assert not remaining.intersection(expired)
    assert {pending, other, recent} <= remaining


# rule: BR-NOTIF-004
@pytest.mark.django_db(transaction=True)
def test_email_cleanup_failure_does_not_stop_reminder_cleanup(
    notification_rules: Any,
    monkeypatch: pytest.MonkeyPatch,
    enqueue: Callable[..., int],
) -> None:
    reminder_job, email_job = enqueue(), enqueue("email")
    _finish(reminder_job, Status.SUCCEEDED)
    _finish(email_job, Status.SUCCEEDED)
    _age([reminder_job, email_job])
    original = app.job_manager.delete_old_jobs

    async def email_unavailable(*args: Any, **kwargs: Any) -> None:
        if kwargs.get("queue") == "email":
            raise RuntimeError("private-queue-error")
        await original(*args, **kwargs)

    monkeypatch.setattr(app.job_manager, "delete_old_jobs", email_unavailable)
    with pytest.raises(DeliveryFailure, match="^email_cleanup_failed$"):
        cleanup_email_jobs(0)
    _cleanup()
    remaining = {job.id for job in app.job_manager.list_jobs()}
    assert reminder_job not in remaining
    assert email_job in remaining


@pytest.mark.django_db
def test_reminder_cleanup_without_policy_fails_safely(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with pytest.raises(RuntimeError, match="^pickup_reminder_cleanup_unavailable$"):
        _cleanup()
    assert "pickup_reminder_cleanup_failed" in caplog.text


def test_reservations_registers_hourly_cleanup_on_its_own_queue() -> None:
    schedules = [
        entry
        for entry in app.periodic_registry.periodic_tasks.values()
        if entry.task.name == "reservations.cleanup_pickup_reminder_jobs"
    ]
    assert len(schedules) == 1
    assert schedules[0].cron == "0 * * * *"
    assert schedules[0].task.queue == "pickup-reminders"


@pytest.mark.parametrize("queue", ["pickup-reminders", "private@example.test"])
def test_cleanup_failure_log_exposes_only_the_registered_queue_name(queue: str) -> None:
    record = logging.LogRecord(
        "modules.reservations.tasks",
        logging.ERROR,
        "",
        0,
        "private-provider-error",
        (),
        None,
    )
    record.event = "pickup_reminder_cleanup_failed"
    record.queue = queue
    payload = json.loads(JsonLogFormatter().format(record))
    assert payload.get("queue") == (
        "pickup-reminders" if queue == "pickup-reminders" else None
    )
    assert "private-provider-error" not in json.dumps(payload)
    assert "private@example.test" not in json.dumps(payload)
