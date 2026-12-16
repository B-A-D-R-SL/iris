# AI contribution: 50% or more AI-generated
"""A household cancels its own reservation (US-43): status, late flag and units."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from modules.reservations.cancellation_services import cancel_reservation
from modules.reservations.domain import cancellation
from modules.reservations.domain.cancellation import CancellationRefused
from modules.reservations.models import Reservation, ReservationStatus
from modules.reservations.services import close_expired_pickups
from modules.reservations.tests.factories import (
    ReservationFactory,
    approved_household,
    open_listing,
)

pytestmark = pytest.mark.django_db

START = datetime(2026, 12, 15, 21, tzinfo=UTC)
END = START + timedelta(hours=2)
BEFORE = START - timedelta(hours=2)
DURING = START + timedelta(minutes=30)
AFTER = END + timedelta(minutes=1)


@pytest.fixture
def listing() -> Any:
    """Five units, three of them reserved: two by this household, one by another."""
    return open_listing(
        BEFORE,
        pickup_start=START,
        pickup_end=END,
        quantity_total=5,
        quantity_reserved=3,
    )


@pytest.fixture
def household() -> Any:
    return approved_household(BEFORE)


@pytest.fixture
def reservation(listing: Any, household: Any) -> Reservation:
    return cast(
        Reservation,
        ReservationFactory(
            listing=listing, household=household, made_by=household.holder, quantity=2
        ),
    )


def _refusal(reservation_id: Any, household_id: Any, now: datetime) -> str:
    with pytest.raises(CancellationRefused) as refused:
        cancel_reservation(reservation_id, household_id, now=now)
    return refused.value.code


def _assert_unchanged(reservation: Reservation, status: str = "reserved") -> None:
    reservation.refresh_from_db()
    assert reservation.status == status
    assert reservation.late_cancel is False
    reservation.listing.refresh_from_db()
    assert reservation.listing.quantity_reserved == 3


# Acceptance criterion 1. rule: BR-RES-016
def test_before_the_window_units_return_and_it_is_not_late(
    reservation: Reservation, listing: Any
) -> None:
    other = cast(Reservation, ReservationFactory(listing=listing))

    cancel_reservation(reservation.pk, reservation.household_id, now=BEFORE)

    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.CANCELLED
    assert reservation.late_cancel is False
    listing.refresh_from_db()
    assert listing.quantity_reserved == 1  # only this household's two units
    other.refresh_from_db()
    assert other.status == ReservationStatus.RESERVED


# Acceptance criterion 2. rule: BR-RES-016
@pytest.mark.parametrize("now", [START, DURING, END], ids=["start", "during", "end"])
def test_during_the_window_it_is_late_and_units_still_return(
    reservation: Reservation, listing: Any, now: datetime
) -> None:
    cancel_reservation(reservation.pk, reservation.household_id, now=now)

    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.CANCELLED
    assert reservation.late_cancel is True
    listing.refresh_from_db()
    assert listing.quantity_reserved == 1


# Both criteria: "no strike". Strikes (US-54) come from no-shows.
@pytest.mark.parametrize("now", [BEFORE, DURING], ids=["before", "during"])
def test_a_cancelled_reservation_never_becomes_a_no_show(
    reservation: Reservation, now: datetime
) -> None:
    cancel_reservation(reservation.pk, reservation.household_id, now=now)

    no_shows, _closed = close_expired_pickups(now=AFTER)

    assert no_shows == 0
    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.CANCELLED


# rule: BR-RES-015
def test_after_the_window_nothing_changes(reservation: Reservation) -> None:
    code = _refusal(reservation.pk, reservation.household_id, AFTER)

    assert code == cancellation.WINDOW_ENDED
    _assert_unchanged(reservation)


# rule: BR-RES-015
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (ReservationStatus.PICKED_UP, cancellation.ALREADY_PICKED_UP),
        (ReservationStatus.CANCELLED, cancellation.ALREADY_CANCELLED),
        (ReservationStatus.CANCELLED_BY_STORE, cancellation.ALREADY_CANCELLED),
        (ReservationStatus.NO_SHOW, cancellation.WINDOW_ENDED),
    ],
)
def test_a_finished_reservation_is_refused_and_unchanged(
    reservation: Reservation, status: ReservationStatus, code: str
) -> None:
    Reservation.objects.filter(pk=reservation.pk).update(status=status)

    assert _refusal(reservation.pk, reservation.household_id, DURING) == code
    _assert_unchanged(reservation, status)


# rule: BR-RES-015 the same answer for both, so nothing leaks.
def test_another_household_cannot_cancel_it(reservation: Reservation) -> None:
    stranger = approved_household(BEFORE)

    for household_id in (stranger.pk, None):
        code = _refusal(reservation.pk, household_id, BEFORE)
        assert code == cancellation.UNKNOWN_RESERVATION
    unknown = _refusal(uuid.uuid4(), reservation.household_id, BEFORE)
    assert unknown == cancellation.UNKNOWN_RESERVATION
    _assert_unchanged(reservation)


def test_a_failure_while_saving_gives_no_units_back(
    reservation: Reservation, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("database unavailable")

    with monkeypatch.context() as patched:
        patched.setattr(Reservation, "save", fail)
        with pytest.raises(RuntimeError, match="database unavailable"):
            cancel_reservation(reservation.pk, reservation.household_id, now=BEFORE)

    _assert_unchanged(reservation)


def test_the_log_line_names_no_one(
    reservation: Reservation,
    caplog: pytest.LogCaptureFixture,
    django_capture_on_commit_callbacks: Any,
) -> None:
    with (
        caplog.at_level(logging.INFO, "modules.reservations.cancellation_services"),
        django_capture_on_commit_callbacks(execute=True),
    ):
        cancel_reservation(reservation.pk, reservation.household_id, now=BEFORE)

    assert [record.getMessage() for record in caplog.records] == [
        "reservation_cancelled"
    ]
    assert reservation.pickup_code not in caplog.text
    assert str(reservation.pk) not in caplog.text
