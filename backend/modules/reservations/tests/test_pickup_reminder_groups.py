# AI contribution: 50% or more AI-generated
"""Pickup details, household/window grouping and contact prefiltering."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from procrastinate.contrib.django import app

from adapters.mailer.fake import get_fake_mailer
from modules.households.tests.factories import HouseholdFactory
from modules.notifications.models import EmailLog
from modules.notifications.tasks import send_email
from modules.reservations import services
from modules.reservations.models import Reservation
from modules.reservations.tests.factories import ReservationFactory, open_listing

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("notification_rules")]
NOW = datetime(2026, 12, 6, 16, tzinfo=UTC)


@pytest.fixture(autouse=True)
def setup(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.PUBLIC_APP_ORIGIN = "https://iris.example.test"
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def reservation() -> Any:
    return ReservationFactory(
        listing=open_listing(NOW, pickup_start=NOW, title="Synthetic bread"),
        household=HouseholdFactory(email="review-pickup@example.test"),
    )


# rule: BR-NOTIF-003
@pytest.mark.parametrize("language", ["fr", "en"])
def test_reminder_names_the_store_item_and_local_pickup_deadline(
    reservation: Any, language: str, django_capture_on_commit_callbacks: Any
) -> None:
    reservation.household.preferred_language = language
    reservation.household.save(update_fields=["preferred_language"])
    with django_capture_on_commit_callbacks(execute=True):
        assert services.queue_pickup_reminders(now=NOW) == 1
    log = EmailLog.objects.get()
    [job] = app.job_manager.list_jobs(lock=f"email:{log.pk}")
    payload: Any = (
        json.loads(job.task_kwargs)
        if isinstance(job.task_kwargs, str)
        else job.task_kwargs
    )
    context: Any = None
    send_email(context, **payload)
    [message] = get_fake_mailer().sent
    assert "Synthetic bread" in message["text"]
    assert reservation.listing.store.name in message["text"]
    assert "13:00" in message["text"]  # 18:00 UTC is 13:00 Montreal in December.
    assert "America/Montreal" in message["text"]
    assert log.language == language


# rule: BR-NOTIF-005
@pytest.mark.parametrize("email", [None, ""])
def test_missing_contacts_are_excluded_before_acquiring_reservation_locks(
    reservation: Any, email: str | None, django_assert_num_queries: Any
) -> None:
    reservation.household.email = email
    reservation.household.save(update_fields=["email"])
    # A single candidate query, with no per-reservation lock or detail queries.
    with django_assert_num_queries(1):
        assert services.queue_pickup_reminders(now=NOW) == 0
    assert EmailLog.objects.count() == 0


# rule: BR-NOTIF-005
def test_a_later_reservation_in_an_already_reminded_window_does_not_send_again(
    reservation: Any,
) -> None:
    assert services.queue_pickup_reminders(now=NOW) == 1
    other: Any = ReservationFactory(
        listing=reservation.listing, household=reservation.household
    )
    assert services.queue_pickup_reminders(now=NOW) == 0
    other.refresh_from_db()
    assert other.pickup_reminder_queued_at == NOW
    assert EmailLog.objects.count() == 1


# rule: BR-NOTIF-005
def test_different_households_or_listings_get_distinct_reminders(
    reservation: Any,
) -> None:
    ReservationFactory(
        listing=reservation.listing,
        household=HouseholdFactory(email="other@example.test"),
    )
    ReservationFactory(
        listing=open_listing(NOW, pickup_start=NOW), household=reservation.household
    )
    assert services.queue_pickup_reminders(now=NOW) == 3
    assert EmailLog.objects.count() == 3


# rule: BR-NOTIF-005
def test_database_rejects_duplicate_household_listing_window_receipts(
    reservation: Any,
) -> None:
    assert services.queue_pickup_reminders(now=NOW) == 1
    reminder_model = apps.get_model("reservations", "PickupReminder")
    receipt = reminder_model.objects.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        reminder_model.objects.create(
            household_id=receipt.household_id,
            listing_id=receipt.listing_id,
            pickup_start=receipt.pickup_start,
            pickup_end=receipt.pickup_end,
        )
    assert reminder_model.objects.count() == 1


# rule: BR-NOTIF-005
def test_a_changed_listing_window_can_remind_a_new_reservation(
    reservation: Any,
) -> None:
    assert services.queue_pickup_reminders(now=NOW) == 1
    reservation.listing.pickup_start = NOW + timedelta(days=1)
    reservation.listing.pickup_end = NOW + timedelta(days=1, hours=2)
    reservation.listing.save(update_fields=["pickup_start", "pickup_end"])
    other: Any = ReservationFactory(
        listing=reservation.listing, household=reservation.household
    )
    assert services.queue_pickup_reminders(now=NOW + timedelta(days=1)) == 1
    assert Reservation.objects.filter(
        pk=other.pk, pickup_reminder_queued_at__isnull=False
    ).exists()
    assert EmailLog.objects.count() == 2


# rule: BR-NOTIF-005
@pytest.mark.django_db(transaction=True)
def test_concurrent_scans_of_different_reservations_share_one_window_receipt(
    reservation: Any,
) -> None:
    ReservationFactory(household=reservation.household, listing=reservation.listing)
    barrier = threading.Barrier(2)

    def scan() -> int:
        try:
            barrier.wait(timeout=10)
            return services.queue_pickup_reminders(now=NOW)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as workers:
        first, second = workers.submit(scan), workers.submit(scan)
        assert first.result(timeout=15) + second.result(timeout=15) == 1
    assert EmailLog.objects.count() == 1
    assert apps.get_model("reservations", "PickupReminder").objects.count() == 1
    assert Reservation.objects.filter(pickup_reminder_queued_at=NOW).count() == 2
