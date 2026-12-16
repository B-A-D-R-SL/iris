# AI contribution: 50% or more AI-generated
"""POST /api/reservations/{id}/cancel/ (US-43) through the API and the database.

Allowed: an active beneficiary, for a reservation of the household it holds,
whatever the file's status. Refused: signed out (401), every other role (403),
a reservation that is not the household's (404) and one that cannot be
cancelled any more (409).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from modules.accounts.tests.factories import UserFactory
from modules.reservations.models import ReservationStatus
from modules.reservations.tests.factories import (
    ReservationFactory,
    approved_household,
    open_listing,
    publish_reservation_rules,
)
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 15, 15, tzinfo=UTC)


@pytest.fixture(autouse=True)
def setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    publish_reservation_rules(NOW - timedelta(days=1))


@pytest.fixture
def household() -> Any:
    return approved_household(NOW)


@pytest.fixture
def reservation(household: Any) -> Any:
    """One reserved unit; pickup starts in an hour."""
    return ReservationFactory(
        listing=open_listing(NOW, quantity_total=1, quantity_reserved=1),
        household=household,
        made_by=household.holder,
    )


def _client(user: Any = None, language: str = "en", **kwargs: Any) -> APIClient:
    client = APIClient(HTTP_ACCEPT_LANGUAGE=language, **kwargs)
    if user is not None:
        client.force_login(user)
    return client


def _url(reservation_id: Any) -> str:
    return f"/api/reservations/{reservation_id}/cancel/"


def _cancel(client: APIClient, reservation: Any) -> Any:
    return client.post(_url(reservation.pk))


def _assert_still_reserved(reservation: Any) -> None:
    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.RESERVED
    reservation.listing.refresh_from_db()
    assert reservation.listing.quantity_reserved == 1


# Main path: the story itself, "so that someone else can have it".
def test_a_cancelled_unit_can_be_reserved_by_someone_else() -> None:
    first, second = approved_household(NOW), approved_household(NOW)
    listing = open_listing(NOW, quantity_total=1)
    order = {"listing_id": str(listing.pk), "quantity": 1}
    mine, theirs = _client(first.holder), _client(second.holder)
    made = mine.post("/api/reservations/", order, format="json")
    assert made.status_code == 201
    sold_out = theirs.post("/api/reservations/", order, format="json")
    assert sold_out.json()["code"] == "sold_out"

    response = mine.post(_url(made.json()["id"]))

    assert response.status_code == 200
    assert response.json() == {
        "id": made.json()["id"],
        "status": "cancelled",
        "late_cancel": False,
    }
    again = theirs.post("/api/reservations/", order, format="json")
    assert again.status_code == 201
    listing.refresh_from_db()
    assert listing.quantity_reserved == 1
    # It stays in the household's history, without its code.
    [row] = mine.get("/api/reservations/me/").json()["results"]
    assert (row["status"], row["upcoming"], row["pickup_code"]) == (
        "cancelled",
        False,
        None,
    )


def test_cancelling_during_the_window_is_marked_late(household: Any) -> None:
    listing = open_listing(
        NOW, pickup_start=NOW - timedelta(minutes=30), quantity_reserved=1
    )
    reservation = ReservationFactory(listing=listing, household=household)

    response = _cancel(_client(household.holder), reservation)

    assert response.status_code == 200
    assert response.json()["late_cancel"] is True
    listing.refresh_from_db()
    assert listing.quantity_reserved == 0


# Cancelling only gives goods back, so the file does not have to be valid.
@pytest.mark.parametrize(
    "changes",
    [{"expires_at": NOW - timedelta(days=1)}, {"status": "renewal_needed"}],
    ids=["expired", "renewal-needed"],
)
def test_a_household_whose_file_is_no_longer_valid_can_cancel(
    household: Any, reservation: Any, changes: dict[str, Any]
) -> None:
    for field, value in changes.items():
        setattr(household, field, value)
    household.save(update_fields=list(changes))

    assert _cancel(_client(household.holder), reservation).status_code == 200


# --- Refusals ------------------------------------------------------------------


def test_signed_out_is_refused(reservation: Any) -> None:
    response = _cancel(_client(), reservation)
    assert response.status_code == 401
    assert response.json()["message"] == "Sign in to cancel a reservation."
    _assert_still_reserved(reservation)


@pytest.mark.parametrize(
    "role", ["store_staff", "store_manager", "intake_worker", "admin"]
)
def test_other_roles_are_refused(role: str, reservation: Any) -> None:
    # Store roles must belong to a store (database constraint).
    store = StoreFactory() if role.startswith("store_") else None
    response = _cancel(_client(UserFactory(role=role, store=store)), reservation)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"
    _assert_still_reserved(reservation)


def test_a_request_without_a_csrf_token_is_refused(
    household: Any, reservation: Any
) -> None:
    client = _client(household.holder, enforce_csrf_checks=True)
    assert _cancel(client, reservation).status_code == 403
    _assert_still_reserved(reservation)


def test_someone_elses_reservation_looks_like_an_unknown_one(
    household: Any, reservation: Any
) -> None:
    stranger = _client(approved_household(NOW).holder)
    no_household = _client(UserFactory(role="beneficiary"))

    answers = [
        _cancel(stranger, reservation),
        _cancel(no_household, reservation),
        _client(household.holder).post(_url(uuid.uuid4())),
    ]

    for answer in answers:
        assert answer.status_code == 404
        assert answer.json() == {
            "code": "unknown_reservation",
            "message": "This reservation does not exist.",
            "fields": {},
        }
    _assert_still_reserved(reservation)


@pytest.mark.parametrize(
    ("status", "code", "english", "french"),
    [
        (
            "picked_up",
            "already_picked_up",
            "This reservation was already picked up.",
            "Cette réservation a déjà été récupérée.",
        ),
        (
            "cancelled",
            "already_cancelled",
            "This reservation is already cancelled.",
            "Cette réservation est déjà annulée.",
        ),
        (
            "no_show",
            "window_ended",
            "The pickup window has ended. This reservation can no longer be cancelled.",
            (
                "La plage de cueillette est terminée. "
                "Cette réservation ne peut plus être annulée."
            ),
        ),
    ],
)
def test_a_finished_reservation_says_why_in_both_languages(
    household: Any, reservation: Any, status: str, code: str, english: str, french: str
) -> None:
    reservation.status = status
    reservation.save(update_fields=["status"])

    for language, message in (("en", english), ("fr", french)):
        response = _cancel(_client(household.holder, language), reservation)
        assert response.status_code == 409
        assert response.json() == {"code": code, "message": message, "fields": {}}


def test_only_post_is_accepted(household: Any, reservation: Any) -> None:
    response = _client(household.holder).get(_url(reservation.pk))
    assert response.status_code == 405
    assert response.json()["message"] == "Reservations can only be cancelled here."
