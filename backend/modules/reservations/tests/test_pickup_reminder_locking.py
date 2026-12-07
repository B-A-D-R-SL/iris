# AI contribution: 50% or more AI-generated
"""First reminder issuance must not invert suspension/store cancellation locks."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import pytest
from django.db import connection, transaction

from modules.households.models import Household
from modules.households.tests.factories import HouseholdFactory
from modules.listings import services as listing_services
from modules.notifications.models import EmailLog
from modules.reservations import services
from modules.reservations.models import PickupReminder
from modules.reservations.tests.factories import ReservationFactory, open_listing

NOW = datetime(2026, 12, 6, 16, tzinfo=UTC)


def _wait_for_lock_or_completion(pid: int, done: threading.Event) -> None:
    for _ in range(500):
        if done.is_set():
            return
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid = %s",
                [pid],
            )
            if cursor.fetchone() == (True,):
                return
        done.wait(0.01)
    raise TimeoutError("The reminder neither completed nor reached its parent lock")


# rule: BR-NOTIF-005
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("cancellation", ["store", "household"])
def test_first_reminder_and_cancellation_use_parent_before_reservation_lock_order(
    notification_rules: Any,
    cancellation: str,
) -> None:
    household: Any = HouseholdFactory(email="cancel-race@example.test")
    listing = open_listing(NOW, pickup_start=NOW, quantity_reserved=1)
    reservation: Any = ReservationFactory(household=household, listing=listing)
    started, done = threading.Event(), threading.Event()
    pids: list[int] = []

    def scan() -> int:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                pids.append(cursor.fetchone()[0])
            started.set()
            return services.queue_pickup_reminders(now=NOW)
        finally:
            done.set()
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            if cancellation == "store":
                listing_services.lock_listings([listing.pk])
            else:
                Household.objects.select_for_update().get(pk=household.pk)
            future = pool.submit(scan)
            assert started.wait(10), "Reminder thread did not start"
            _wait_for_lock_or_completion(pids[0], done)
            if cancellation == "store":
                ids = listing_services.cancel_all_for_store(listing.store_id, now=NOW)
                services.cancel_for_cancelled_listings(
                    ids, store_name="Synthetic store"
                )
            else:
                services.cancel_open_for_household(household.pk)
        assert future.result(timeout=15) == 0
    reservation.refresh_from_db()
    assert reservation.status == (
        "cancelled_by_store" if cancellation == "store" else "cancelled"
    )
    assert PickupReminder.objects.count() == 0
    assert EmailLog.objects.filter(template_key="pickup_window_open").count() == 0
