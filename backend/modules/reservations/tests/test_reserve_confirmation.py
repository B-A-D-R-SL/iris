# AI contribution: 50% or more AI-generated
"""reserve() queues the confirmation email (US-42), and only for a saved reservation."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import transaction
from django.utils import timezone

from modules.notifications.models import EmailLog
from modules.reservations import services
from modules.reservations.models import Reservation
from modules.reservations.services import ReservationRefused, reserve
from modules.reservations.tests.factories import (
    approved_household,
    open_listing,
    publish_reservation_rules,
)

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 11, 9, 15, tzinfo=UTC)  # 10:00 in Montreal


@pytest.fixture
def case(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Rules in effect, an approved household, 5 units at most 2 per household."""
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    publish_reservation_rules(NOW - timedelta(days=1))
    household = approved_household(NOW)
    return SimpleNamespace(
        user=household.holder,
        household=household,
        listing=open_listing(NOW, quantity_total=5, max_per_household=2),
    )


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, str, dict[str, Any]]]:
    """Capture the emails reserve() asks for instead of creating email jobs."""
    calls: list[tuple[Any, str, dict[str, Any]]] = []
    monkeypatch.setattr(
        services.notification_services,
        "send",
        lambda to, key, context: calls.append((to, key, dict(context))),
    )
    return calls


def _reserve(case: SimpleNamespace, quantity: int = 1) -> Reservation:
    return reserve(
        case.user, case.household.pk, case.listing.pk, quantity=quantity, now=NOW
    )


# Acceptance criterion 2 at the service: one email, to the account that reserved.
# rule: BR-RES-014
def test_reserving_queues_one_confirmation_with_the_pickup_details(
    case: SimpleNamespace, sent: list
) -> None:
    reservation = _reserve(case, quantity=2)

    store = case.listing.store
    expected = {
        "listing_title": case.listing.title,
        "quantity": "2",
        "store_name": store.name,
        "store_street_number": store.street_number,
        "store_street_name": store.street_name,
        "store_city": store.city,
        "store_postal_code": store.postal_code,
        "pickup_start": case.listing.pickup_start.isoformat(),
        "pickup_end": case.listing.pickup_end.isoformat(),
        "pickup_code": reservation.pickup_code,
    }
    if store.unit:
        expected["store_unit"] = store.unit
    assert sent == [(case.user, "reservation_confirmed", expected)]


def test_the_store_unit_is_sent_when_the_store_has_one(
    case: SimpleNamespace, sent: list
) -> None:
    case.listing.store.unit = "101"
    case.listing.store.save()

    _reserve(case)

    [(_user, _key, context)] = sent
    assert context["store_unit"] == "101"


# Edge case: a refusal changes nothing, so nothing is emailed either.
def test_a_refused_reservation_sends_no_email(
    case: SimpleNamespace, sent: list
) -> None:
    with pytest.raises(ReservationRefused):
        _reserve(case, quantity=3)  # more than the listing's 2 per household

    assert sent == []


@pytest.mark.usefixtures("notification_rules")
def test_the_email_is_queued_only_after_the_reservation_commits(
    case: SimpleNamespace, django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        reservation = _reserve(case)

    log = EmailLog.objects.get(template_key="reservation_confirmed")
    assert log.to_email == case.user.email
    assert log.user_id == case.user.pk
    assert log.status == EmailLog.Status.PENDING
    assert Reservation.objects.filter(pk=reservation.pk).exists()
    assert callbacks  # the queue insertion waits for the commit


# Failure path: a reservation that rolls back leaves no email behind.
@pytest.mark.usefixtures("notification_rules")
def test_a_rolled_back_reservation_leaves_no_email(case: SimpleNamespace) -> None:
    with pytest.raises(RuntimeError), transaction.atomic():
        _reserve(case)
        raise RuntimeError("the caller's transaction fails after reserving")

    assert not Reservation.objects.exists()
    assert not EmailLog.objects.exists()


# Failure path: an address the email cannot go to never undoes the reservation.
@pytest.mark.usefixtures("notification_rules")
def test_an_unusable_address_is_logged_and_the_reservation_kept(
    case: SimpleNamespace,
) -> None:
    case.user.email = "not-an-address"
    case.user.save()

    reservation = _reserve(case)

    log = EmailLog.objects.get(template_key="reservation_confirmed")
    assert log.status == EmailLog.Status.FAILED
    assert log.error == "email_recipient_invalid"
    assert Reservation.objects.filter(pk=reservation.pk).exists()
