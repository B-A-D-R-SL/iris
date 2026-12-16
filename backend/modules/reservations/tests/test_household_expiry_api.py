# AI contribution: 50% or more AI-generated
"""US-28 (#483), T-04.28.1 (#762): reservation limits and retained history.

These API/database regressions cover existing expiry guards. The 02:00 job
that persists renewal_needed is a separate, still-missing build task.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from modules.reservations.models import Reservation, ReservationStatus
from modules.reservations.tests.factories import (
    ReservationFactory,
    approved_household,
    open_listing,
    publish_reservation_rules,
)

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 10, 7, tzinfo=UTC)
RESERVE_URL = "/api/reservations/"
HISTORY_URL = "/api/reservations/me/"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    publish_reservation_rules(NOW - timedelta(days=1))


def _client(holder: Any, language: str) -> APIClient:
    client = APIClient(HTTP_ACCEPT_LANGUAGE=language)
    client.force_login(holder)
    return client


def _reserve(client: APIClient, listing: Any) -> Any:
    return client.post(
        RESERVE_URL,
        {"listing_id": str(listing.pk), "quantity": 1},
        format="json",
    )


# rule: BR-RES-006
@pytest.mark.parametrize("language", ["en", "fr"])
@pytest.mark.parametrize(
    ("expires_at", "expected_status"),
    [
        (NOW + timedelta(microseconds=1), 201),
        (NOW, 403),
        (NOW - timedelta(microseconds=1), 403),
        (None, 403),
    ],
    ids=["just-before-expiry", "at-expiry", "just-after-expiry", "missing-expiry"],
)
def test_approved_household_can_reserve_only_before_its_expiry(
    language: str, expires_at: datetime | None, expected_status: int
) -> None:
    household = approved_household(NOW, expires_at=expires_at)
    listing = open_listing(NOW)

    response = _reserve(_client(household.holder, language), listing)

    assert response.status_code == expected_status
    listing.refresh_from_db()
    if expected_status == 201:
        reservation = Reservation.objects.get(pk=response.json()["id"])
        assert reservation.household_id == household.pk
        assert reservation.listing_id == listing.pk
        assert reservation.quantity == listing.quantity_reserved == 1
    else:
        assert response.json()["code"] == "household_not_approved"
        assert not Reservation.objects.exists()
        assert listing.quantity_reserved == 0


# rules: BR-RES-006, BR-RES-011
@pytest.mark.parametrize("language", ["en", "fr"])
@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": NOW + timedelta(seconds=1)},
        {"expires_at": NOW},
        {"status": "renewal_needed"},
        {"status": "suspended"},
    ],
    ids=["at-expiry", "past-expiry", "renewal-needed", "suspended"],
)
def test_losing_approval_refuses_new_reservations_and_preserves_own_history(
    language: str, changes: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    household = approved_household(NOW)
    client = _client(household.holder, language)
    listing = open_listing(NOW)
    created = _reserve(client, listing)
    assert created.status_code == 201

    past_listing = open_listing(NOW - timedelta(days=2))
    history_ids = {created.json()["id"]}
    for status in ReservationStatus.values:
        if status == ReservationStatus.RESERVED:
            continue
        past: Any = ReservationFactory(
            household=household,
            made_by=household.holder,
            listing=past_listing,
            status=status,
        )
        history_ids.add(str(past.pk))
    other_household = approved_household(NOW)
    ReservationFactory(household=other_household, made_by=other_household.holder)
    before = client.get(HISTORY_URL)
    assert before.status_code == 200
    assert {row["id"] for row in before.json()["results"]} == history_ids

    # Only the household's status/expiry and the clock change. In particular,
    # renewal_needed and suspended must refuse even with a future expiry.
    for field, value in changes.items():
        setattr(household, field, value)
    household.save(update_fields=list(changes))
    monkeypatch.setattr(timezone, "now", lambda: NOW + timedelta(seconds=1))
    available_listing = open_listing(NOW)
    reservations_before = list(Reservation.objects.order_by("pk").values())

    refused = _reserve(client, available_listing)

    assert refused.status_code == 403
    assert refused.json()["code"] == "household_not_approved"
    assert list(Reservation.objects.order_by("pk").values()) == reservations_before
    listing.refresh_from_db()
    available_listing.refresh_from_db()
    assert listing.quantity_reserved == 1
    assert available_listing.quantity_reserved == 0
    after = client.get(HISTORY_URL)
    assert after.status_code == 200
    assert after.json() == before.json()
