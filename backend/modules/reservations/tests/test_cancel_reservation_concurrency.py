# AI contribution: 50% or more AI-generated
"""A household cancelling at the same moment as something else (US-43).

Real threads on real connections (``transaction=True``). The units must come
back exactly once, and a reservation is either cancelled or picked up, never
both.
"""

import threading
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from django.db import connection, transaction

from modules.accounts.tests.factories import UserFactory
from modules.listings.services import cancel_all_for_store
from modules.reservations.cancellation_services import cancel_reservation
from modules.reservations.domain.cancellation import CancellationRefused
from modules.reservations.domain.pickup import PickupRefused
from modules.reservations.models import Reservation, ReservationStatus
from modules.reservations.services import cancel_for_cancelled_listings, confirm_pickup
from modules.reservations.tests.factories import (
    ReservationFactory,
    approved_household,
    open_listing,
)

pytestmark = pytest.mark.django_db(transaction=True)

NOW = datetime(2026, 12, 15, 21, 30, tzinfo=UTC)
POLL = threading.Event()  # never set: its wait() is the pause between checks


@pytest.fixture
def reservation() -> Reservation:
    """Two units, half an hour into the pickup window."""
    household = approved_household(NOW)
    listing = open_listing(
        NOW,
        pickup_start=NOW - timedelta(minutes=30),
        quantity_total=5,
        quantity_reserved=3,
    )
    return cast(
        Reservation,
        ReservationFactory(
            listing=listing, household=household, made_by=household.holder, quantity=2
        ),
    )


def _cancel(reservation: Reservation) -> str:
    try:
        cancel_reservation(reservation.pk, reservation.household_id, now=NOW)
    except CancellationRefused as refused:
        return refused.code
    return "cancelled"


def _run_together(calls: list[Callable[[], str]]) -> list[str]:
    """Start every call at the same moment, each on its own connection."""
    barrier = threading.Barrier(len(calls))

    def run(call: Callable[[], str]) -> str:
        try:
            barrier.wait(10)
            return call()
        finally:
            connection.close()

    with ThreadPoolExecutor(len(calls)) as pool:
        futures = [pool.submit(run, call) for call in calls]
        return [future.result(30) for future in futures]


def _connection_pid() -> int:
    """The PostgreSQL process of this thread's connection."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_backend_pid()")
        return int(cursor.fetchone()[0])


def _wait_until_this_connection_blocks(other: list[int]) -> None:
    """Return once the connection whose PID is in ``other`` waits for this one."""
    for _ in range(500):  # at most about 10 seconds
        if other:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [other[0]]
                )
                if cursor.fetchone()[0]:
                    return
        POLL.wait(0.02)
    raise AssertionError("The cancellation never waited for the deactivation.")


# rule: BR-RES-016 a double tap gives the units back once.
def test_cancelling_twice_at_once_returns_the_units_once(
    reservation: Reservation,
) -> None:
    outcomes = _run_together([lambda: _cancel(reservation)] * 4)

    assert Counter(outcomes) == Counter({"cancelled": 1, "already_cancelled": 3})
    reservation.listing.refresh_from_db()
    assert reservation.listing.quantity_reserved == 1


# rule: BR-RES-015
def test_cancelling_while_the_store_confirms_has_one_winner(
    reservation: Reservation,
) -> None:
    staff = UserFactory(role="store_staff", store=reservation.listing.store)

    def confirm() -> str:
        try:
            confirm_pickup(reservation.pk, staff, now=NOW)
        except PickupRefused as refused:
            return refused.code
        return "picked_up"

    cancelled, confirmed = _run_together([lambda: _cancel(reservation), confirm])

    reservation.refresh_from_db()
    reservation.listing.refresh_from_db()
    if cancelled == "cancelled":
        assert confirmed == "cancelled"  # the store hears it was cancelled
        assert reservation.status == ReservationStatus.CANCELLED
        assert reservation.listing.quantity_reserved == 1
    else:
        assert (cancelled, confirmed) == ("already_picked_up", "picked_up")
        assert reservation.status == ReservationStatus.PICKED_UP
        assert reservation.listing.quantity_reserved == 3


# rule: BR-STORE-003 listing first, then reservation, on both sides.
def test_cancelling_during_a_store_deactivation_does_not_deadlock(
    reservation: Reservation,
) -> None:
    listing_locked = threading.Event()
    cancelling: list[int] = []

    def deactivate() -> str:
        with transaction.atomic():
            ids = cancel_all_for_store(reservation.listing.store_id, now=NOW)
            listing_locked.set()
            _wait_until_this_connection_blocks(cancelling)
            return str(cancel_for_cancelled_listings(ids, store_name="Demo"))

    def cancel() -> str:
        assert listing_locked.wait(10)
        cancelling.append(_connection_pid())
        return _cancel(reservation)

    outcomes: list[Any] = _run_together([deactivate, cancel])

    # The store held the listing first; the household then finds it cancelled.
    assert outcomes == ["1", "already_cancelled"]
    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.CANCELLED_BY_STORE
    reservation.listing.refresh_from_db()
    assert reservation.listing.quantity_reserved == 3
