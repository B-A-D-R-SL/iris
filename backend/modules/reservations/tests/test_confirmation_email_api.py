# AI contribution: 50% or more AI-generated
"""US-42 through the API and the database: POST /api/reservations/ emails the
pickup details to the account that reserved, and nobody else gets an email.

Main path: the reservation is saved, its email logged and queued after the
commit, then the real email task renders and delivers it to the fake mailer.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from adapters.mailer.fake import get_fake_mailer
from modules.accounts.tests.factories import UserFactory
from modules.notifications.models import EmailLog
from modules.notifications.tasks import send_email
from modules.reservations.models import Reservation
from modules.reservations.tests.factories import (
    approved_household,
    open_listing,
    publish_reservation_rules,
)
from modules.stores.tests.factories import StoreFactory

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("notification_rules")]

# 10:00 in Montréal; the listing's pickup is 11:00 to 13:00 the same day.
NOW = datetime(2026, 11, 9, 15, tzinfo=UTC)
URL = "/api/reservations/"
ORIGIN = "https://iris.example.test"
# Run the email task directly, not from the worker: no Procrastinate job context.
DIRECT_CONTEXT: Any = None


@pytest.fixture(autouse=True)
def setup(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    settings.PUBLIC_APP_ORIGIN = ORIGIN
    publish_reservation_rules(NOW - timedelta(days=1))


@pytest.fixture
def queued(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Keep the queued email jobs, so the test can run the real task on them."""
    jobs: list[dict[str, Any]] = []
    monkeypatch.setattr(send_email, "configure", lambda **kwargs: send_email)
    monkeypatch.setattr(send_email, "defer", lambda **kwargs: jobs.append(kwargs))
    return jobs


@pytest.fixture
def listing() -> Any:
    store = StoreFactory(
        name="Boulangerie Exemple",
        street_number="1234",
        street_name="rue Exemple",
        unit="101",
        city="Montréal",
        postal_code="H2X 1Y4",
    )
    return open_listing(
        NOW,
        store=store,
        title="Pains de la veille",
        quantity_total=5,
        max_per_household=2,
    )


@pytest.fixture
def household() -> Any:
    holder = UserFactory(
        role="beneficiary",
        first_name="Fatou",
        last_name="Diallo",
        email="fatou.diallo@example.test",
    )
    return approved_household(NOW, holder=holder, phone="+15145550199")


def _post(user: Any, listing: Any, quantity: int = 1) -> Any:
    client = APIClient()
    if user is not None:
        client.force_login(user)
    return client.post(
        URL, {"listing_id": str(listing.pk), "quantity": quantity}, format="json"
    )


def _deliver(jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Run the queued email task, as the worker would, and return what was sent."""
    [job] = jobs
    send_email(DIRECT_CONTEXT, **job)
    [message] = get_fake_mailer().sent
    return message


# Acceptance criterion 2, main path through the API, database, queue and worker.
# rule: BR-RES-014
def test_reserving_emails_the_pickup_details_to_the_account(
    household: Any,
    listing: Any,
    queued: list,
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        response = _post(household.holder, listing, quantity=2)

    assert response.status_code == 201
    reservation = Reservation.objects.get(pk=response.json()["id"])
    log = EmailLog.objects.get(template_key="reservation_confirmed")
    assert log.to_email == "fatou.diallo@example.test"
    assert log.user_id == household.holder.pk
    assert log.language == "fr"

    message = _deliver(queued)

    assert message["to"] == ["fatou.diallo@example.test"]
    assert message["subject"] == "Votre réservation Iris est confirmée"
    text = message["text"]
    assert "Votre réservation est confirmée : 2 × Pains de la veille." in text
    assert "Commerce : Boulangerie Exemple" in text
    assert "Adresse : 1234, rue Exemple, local 101, Montréal H2X 1Y4" in text
    assert "Cueillette : lundi 9 novembre 2026, de 11 h à 13 h" in text
    assert f"Code de cueillette : {reservation.pickup_code}" in text
    log.refresh_from_db()
    assert log.status == EmailLog.Status.SENT


# Acceptance criterion 2, "no other personal details".
def test_the_email_carries_no_personal_details(
    household: Any,
    listing: Any,
    queued: list,
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        _post(household.holder, listing)

    message = _deliver(queued)

    for detail in ("Fatou", "Diallo", "fatou.diallo@example.test", "5550199"):
        assert detail not in message["subject"]
        assert detail not in message["text"]
        assert detail not in message["html"]
    assert str(household.pk) not in message["text"]


# BR-NOTIF-003: the account's own language.
def test_an_english_account_gets_the_email_in_english(
    household: Any,
    listing: Any,
    queued: list,
    django_capture_on_commit_callbacks: Any,
) -> None:
    household.holder.preferred_language = "en"
    household.holder.save()

    with django_capture_on_commit_callbacks(execute=True):
        _post(household.holder, listing)

    message = _deliver(queued)
    assert message["subject"] == "Your Iris reservation is confirmed"
    assert "Store: Boulangerie Exemple" in message["text"]
    assert "Pickup: Monday, November 9, 2026, from 11 a.m. to 1 p.m." in message["text"]


# Every role that may not reserve gets no reservation and no email.
@pytest.mark.parametrize(
    ("role", "status"),
    [
        (None, 401),
        ("store_staff", 403),
        ("store_manager", 403),
        ("intake_worker", 403),
        ("admin", 403),
        ("beneficiary", 403),  # a beneficiary without an approved household
    ],
)
def test_refused_callers_get_no_email(
    role: str | None,
    status: int,
    listing: Any,
    queued: list,
    django_capture_on_commit_callbacks: Any,
) -> None:
    store = StoreFactory() if role and role.startswith("store_") else None
    user = UserFactory(role=role, store=store) if role else None

    with django_capture_on_commit_callbacks(execute=True):
        response = _post(user, listing)

    assert response.status_code == status
    assert not Reservation.objects.exists()
    assert not EmailLog.objects.exists()
    assert queued == []


# Edge case: a business refusal (sold out) sends nothing either.
def test_a_sold_out_listing_sends_no_email(
    household: Any, queued: list, django_capture_on_commit_callbacks: Any
) -> None:
    sold_out = open_listing(NOW, quantity_total=1, quantity_reserved=1)

    with django_capture_on_commit_callbacks(execute=True):
        response = _post(household.holder, sold_out)

    assert response.status_code == 409
    assert response.json()["code"] == "sold_out"
    assert not EmailLog.objects.exists()
    assert queued == []
