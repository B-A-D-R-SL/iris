# AI contribution: 50% or more AI-generated
"""US-58: one reminder when a reserved pickup window opens, never outside it."""

import json
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from procrastinate.contrib.django import app
from procrastinate.jobs import Job
from rest_framework.test import APIClient

from adapters.mailer.fake import get_fake_mailer
from modules.households.tests.factories import HouseholdFactory
from modules.listings import queries as listing_queries
from modules.notifications.models import EmailLog
from modules.notifications.tasks import DeliveryFailure, send_email
from modules.reservations import services
from modules.reservations.models import ReservationStatus
from modules.reservations.tests.factories import (
    ReservationFactory,
    approved_household,
    open_listing,
    publish_reservation_rules,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("notification_rules")]
NOW = datetime(2026, 12, 5, 16, tzinfo=UTC)


@pytest.fixture(autouse=True)
def reminder_settings(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.PUBLIC_APP_ORIGIN = "https://iris.example.test"
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def reservation() -> Any:
    return ReservationFactory(
        listing=open_listing(NOW, pickup_start=NOW),
        household=HouseholdFactory(email="pickup-contact@example.test"),
    )


def _deliver_job(job: Job) -> None:
    # DjangoConnector may return JSON text; the native worker decodes it too.
    payload: Any = (
        json.loads(job.task_kwargs)
        if isinstance(job.task_kwargs, str)
        else job.task_kwargs
    )
    context: Any = None  # Direct task execution has no worker-injected JobContext.
    send_email(context, **payload)


# rule: BR-NOTIF-005
# Removing the start/end comparison would send outside the pickup window.
@pytest.mark.parametrize(
    ("offset", "expected"),
    [(-1, 0), (0, 1), (1, 1), (7200, 1), (7201, 0)],
)
def test_only_the_open_window_including_both_boundaries_is_reminded(
    reservation: Any, offset: int, expected: int
) -> None:
    moment = NOW + timedelta(seconds=offset)
    assert services.queue_pickup_reminders(now=moment) == expected
    assert (
        EmailLog.objects.filter(template_key="pickup_window_open").count() == expected
    )
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at == (moment if expected else None)


# rule: BR-NOTIF-005
@pytest.mark.parametrize("status", list(ReservationStatus))
def test_only_reserved_reservations_get_a_reminder(
    reservation: Any, status: str
) -> None:
    reservation.status = status
    reservation.save(update_fields=["status"])
    expected = 1 if status == "reserved" else 0
    assert services.queue_pickup_reminders(now=NOW) == expected
    assert EmailLog.objects.count() == expected


# rule: BR-NOTIF-005
@pytest.mark.parametrize("status", ["closed", "cancelled"])
def test_unpublished_listing_never_triggers_a_pickup_reminder(
    reservation: Any, status: str
) -> None:
    reservation.listing.status = status
    reservation.listing.save(update_fields=["status"])
    assert services.queue_pickup_reminders(now=NOW) == 0
    assert EmailLog.objects.count() == 0


# rule: BR-NOTIF-005
def test_sold_out_listing_still_reminds_its_reservation(reservation: Any) -> None:
    listing = reservation.listing
    listing.quantity_reserved = listing.quantity_total
    listing.save(update_fields=["quantity_reserved"])
    assert services.queue_pickup_reminders(now=NOW) == 1
    assert EmailLog.objects.get().template_key == "pickup_window_open"


# rule: BR-NOTIF-005
def test_repeated_scans_record_only_one_reminder(reservation: Any) -> None:
    assert services.queue_pickup_reminders(now=NOW) == 1
    assert services.queue_pickup_reminders(now=NOW + timedelta(minutes=1)) == 0
    assert EmailLog.objects.count() == 1
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at == NOW


# rule: BR-NOTIF-005
def test_reservations_for_the_same_household_and_listing_window_share_one_reminder(
    reservation: Any,
) -> None:
    other: Any = ReservationFactory(
        listing=reservation.listing, household=reservation.household
    )
    assert services.queue_pickup_reminders(now=NOW) == 1
    assert EmailLog.objects.get().to_email == "pickup-contact@example.test"
    for item in (reservation, other):
        item.refresh_from_db()
        assert item.pickup_reminder_queued_at == NOW


# rule: BR-NOTIF-005
def test_no_email_is_skipped_without_marking_the_reservation(reservation: Any) -> None:
    reservation.household.email = None
    reservation.household.save(update_fields=["email"])
    assert services.queue_pickup_reminders(now=NOW) == 0
    assert EmailLog.objects.count() == 0
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at is None


# rule: BR-NOTIF-002
def test_invalid_recipient_records_failed_metadata_without_a_job(
    reservation: Any,
    django_capture_on_commit_callbacks: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    reservation.household.email = "invalid-address"
    reservation.household.save(update_fields=["email"])
    with django_capture_on_commit_callbacks(execute=True):
        assert services.queue_pickup_reminders(now=NOW) == 1
    log = EmailLog.objects.get()
    assert (log.status, log.error, log.attempts) == (
        "failed",
        "email_recipient_invalid",
        0,
    )
    assert app.job_manager.list_jobs(lock=f"email:{log.pk}") == []
    assert get_fake_mailer().sent == []
    assert "pickup_reminder_recorded" in caplog.text


# rule: BR-NOTIF-002
def test_outer_rollback_removes_the_log_marker_and_job(
    reservation: Any, django_capture_on_commit_callbacks: Any
) -> None:
    with (
        django_capture_on_commit_callbacks(execute=True),
        pytest.raises(ValueError, match="rollback"),
        transaction.atomic(),
    ):
        assert services.queue_pickup_reminders(now=NOW) == 1
        log_id = EmailLog.objects.get().pk
        raise ValueError("rollback")
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at is None
    assert EmailLog.objects.count() == 0
    assert app.job_manager.list_jobs(lock=f"email:{log_id}") == []


# rule: BR-NOTIF-003
@pytest.mark.parametrize(
    ("language", "subject_word"), [("fr", "cueillette"), ("en", "pickup")]
)
def test_reminder_delivers_in_the_households_saved_language(
    reservation: Any,
    language: str,
    subject_word: str,
    django_capture_on_commit_callbacks: Any,
) -> None:
    reservation.household.preferred_language = language
    reservation.household.save(update_fields=["preferred_language"])
    with django_capture_on_commit_callbacks(execute=True):
        assert services.queue_pickup_reminders(now=NOW) == 1
    log = EmailLog.objects.get()
    [job] = app.job_manager.list_jobs(lock=f"email:{log.pk}")
    _deliver_job(job)
    [message] = get_fake_mailer().sent
    assert message["to"] == ["pickup-contact@example.test"]
    assert subject_word in message["subject"].lower()
    assert "https://iris.example.test/sign-in" in message["text"]
    assert reservation.pickup_code not in message["text"]
    log.refresh_from_db()
    assert (log.language, log.status, log.attempts) == (language, "sent", 1)


def test_naive_clock_is_refused_before_any_reminder_is_recorded(
    reservation: Any,
) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        services.queue_pickup_reminders(now=NOW.replace(tzinfo=None))
    assert EmailLog.objects.count() == 0


# rule: BR-NOTIF-005
def test_periodic_worker_uses_execution_time_instead_of_its_stale_timestamp(
    reservation: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = app.tasks.get("reservations.send_pickup_reminders")
    assert task is not None, "The pickup reminder worker must be registered"
    task(timestamp=int((NOW - timedelta(days=1)).timestamp()))
    assert EmailLog.objects.count() == 1
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at == NOW
    # A delayed job must never notify a household after its window has ended.
    other: Any = ReservationFactory(
        listing=reservation.listing, household=reservation.household
    )
    monkeypatch.setattr(timezone, "now", lambda: NOW + timedelta(days=1))
    task(timestamp=int(NOW.timestamp()))
    other.refresh_from_db()
    assert other.pickup_reminder_queued_at is None
    assert EmailLog.objects.count() == 1


def test_periodic_worker_sanitizes_database_failures(
    reservation: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    task = app.tasks.get("reservations.send_pickup_reminders")
    assert task is not None, "The pickup reminder worker must be registered"

    def unavailable(*args: Any, **kwargs: Any) -> Any:
        raise DatabaseError("private-driver-detail@example.test")

    monkeypatch.setattr(listing_queries, "pickup_reminder_listings", unavailable)
    with pytest.raises(RuntimeError, match="^pickup_reminders_unavailable$"):
        task(timestamp=0)
    assert "private-driver-detail" not in caplog.text
    assert "pickup_reminders_failed" in caplog.text
    assert EmailLog.objects.count() == 0
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at is None


def test_reminder_worker_is_registered_for_every_minute() -> None:
    schedules = [
        entry
        for entry in app.periodic_registry.periodic_tasks.values()
        if entry.task.name == "reservations.send_pickup_reminders"
    ]
    assert len(schedules) == 1
    assert schedules[0].cron == "* * * * *"
    assert schedules[0].task.queue == "pickup-reminders"


# rule: BR-NOTIF-005
# No new endpoint: this follows the existing authorized reserve API to delivery.
def test_api_created_reservation_is_reminded_when_its_window_opens(
    monkeypatch: pytest.MonkeyPatch, django_capture_on_commit_callbacks: Any
) -> None:
    household = approved_household(
        NOW, email="api-pickup@example.test", preferred_language="en"
    )
    publish_reservation_rules(NOW - timedelta(days=1))
    listing = open_listing(NOW)
    client = APIClient()
    client.force_login(household.holder)
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            "/api/reservations/", {"listing_id": str(listing.pk)}, format="json"
        )
    assert response.status_code == 201
    saved = household.reservations.get(pk=response.json()["id"])
    assert saved.status == "reserved"
    confirmation = EmailLog.objects.get(template_key="reservation_confirmed")
    assert len(app.job_manager.list_jobs(lock=f"email:{confirmation.pk}")) == 1
    assert services.queue_pickup_reminders() == 0
    monkeypatch.setattr(timezone, "now", lambda: listing.pickup_start)
    task = app.tasks.get("reservations.send_pickup_reminders")
    assert task is not None, "The pickup reminder worker must be registered"
    with django_capture_on_commit_callbacks(execute=True):
        task(timestamp=int(listing.pickup_start.timestamp()))
    reminder = EmailLog.objects.get(template_key="pickup_window_open")
    [job] = app.job_manager.list_jobs(lock=f"email:{reminder.pk}")
    assert job.task_name == "notifications.send_email"
    _deliver_job(job)
    saved.refresh_from_db()
    assert saved.pickup_reminder_queued_at == listing.pickup_start
    assert get_fake_mailer().sent[0]["to"] == ["api-pickup@example.test"]
    reminder.refresh_from_db()
    assert reminder.status == "sent"


# rule: BR-NOTIF-002
def test_queue_failure_is_observable_without_repeated_issuance(
    reservation: Any,
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: Any,
) -> None:
    def unavailable(**kwargs: Any) -> None:
        raise RuntimeError("private-queue-detail")

    monkeypatch.setattr(send_email, "defer", unavailable)
    monkeypatch.setattr(send_email, "configure", lambda **kwargs: send_email)
    with django_capture_on_commit_callbacks(execute=True):
        assert services.queue_pickup_reminders(now=NOW) == 1
    assert services.queue_pickup_reminders(now=NOW) == 0
    log = EmailLog.objects.get()
    assert (log.status, log.error, log.attempts) == ("failed", "queue_unavailable", 0)
    reservation.refresh_from_db()
    assert reservation.status == "reserved"
    assert reservation.pickup_reminder_queued_at == NOW
    assert app.job_manager.list_jobs(lock=f"email:{log.pk}") == []


# rule: BR-NOTIF-001
def test_provider_failure_retries_the_same_reminder_without_reissuing(
    reservation: Any, django_capture_on_commit_callbacks: Any
) -> None:
    from adapters.mailer.base import MailerError

    with django_capture_on_commit_callbacks(execute=True):
        assert services.queue_pickup_reminders(now=NOW) == 1
    log = EmailLog.objects.get()
    [job] = app.job_manager.list_jobs(lock=f"email:{log.pk}")
    get_fake_mailer().error = MailerError("transport_unavailable")
    with pytest.raises(DeliveryFailure, match="^transport_unavailable$"):
        _deliver_job(job)
    log.refresh_from_db()
    assert (log.status, log.attempts) == ("retrying", 1)
    assert services.queue_pickup_reminders(now=NOW) == 0
    get_fake_mailer().error = None
    _deliver_job(job)
    log.refresh_from_db()
    assert (log.status, log.attempts) == ("sent", 2)
    assert len(get_fake_mailer().sent) == 1


# rule: BR-NOTIF-005
def test_clock_is_rechecked_after_selecting_candidates(
    reservation: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    moments = iter([NOW, NOW + timedelta(days=1)])
    monkeypatch.setattr(timezone, "now", lambda: next(moments))
    assert services.queue_pickup_reminders() == 0
    assert EmailLog.objects.count() == 0
    reservation.refresh_from_db()
    assert reservation.pickup_reminder_queued_at is None


# rule: BR-NOTIF-005
@pytest.mark.django_db(transaction=True)
def test_overlapping_scans_issue_only_one_reminder(reservation: Any) -> None:
    issued, release = threading.Event(), threading.Event()
    errors: list[BaseException] = []
    results: list[int] = []

    def first_scan() -> None:
        try:
            with transaction.atomic():
                results.append(services.queue_pickup_reminders(now=NOW))
                issued.set()
                if not release.wait(10):
                    raise TimeoutError("The second scan did not finish")
        except BaseException as exc:  # noqa: BLE001 - report thread failures.
            errors.append(exc)
            issued.set()
        finally:
            connection.close()

    thread = threading.Thread(target=first_scan)
    thread.start()
    try:
        assert issued.wait(10), "The first scan did not reach issuance"
        assert services.queue_pickup_reminders(now=NOW) == 0
    finally:
        release.set()
        thread.join(15)
    assert not thread.is_alive()
    assert errors == []
    assert results == [1]
    assert EmailLog.objects.count() == 1
    # Procrastinate's unmanaged job tables survive Django's transaction-test
    # flush; earlier tests may legitimately leave unrelated terminal jobs.
    log = EmailLog.objects.get()
    [job] = app.job_manager.list_jobs(lock=f"email:{log.pk}")
    assert job.task_name == "notifications.send_email"
