# AI contribution: 50% or more AI-generated
"""US-27: only the holder sees the file, with its Montréal expiry countdown."""

from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from modules.accounts.tests.factories import UserFactory
from modules.households.models import Household
from modules.households.tests.factories import HouseholdFactory
from modules.rules.domain.schemas import DEFAULT_RULE_VALUES
from modules.rules.services import publish
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 11, 1, 3, 30, tzinfo=UTC)  # October 31 in Montréal.
URL = reverse("households-me")


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(timezone, "now", lambda: NOW)


@pytest.fixture
def holder(client):
    user = UserFactory(role="beneficiary")
    client.force_login(user)
    return user


@pytest.fixture
def publish_banner_rule():
    publisher = UserFactory(role="admin")

    def publish_rule(days=None, *, effective_from=NOW):
        values = DEFAULT_RULE_VALUES["file_validity"].copy()
        if days is not None:
            values["renewal_banner_days"] = days
        return publish(
            "file_validity", values, publisher, effective_from=effective_from
        )

    return publish_rule


# rule: BR-HH-HOME-002
@pytest.mark.parametrize(
    ("expiry", "days_left", "show_renewal", "refresh_after_ms"),
    [
        (datetime(2026, 12, 1, 5, tzinfo=UTC), 31, False, 30 * 60 * 1000),
        (datetime(2026, 11, 30, 5, 15, tzinfo=UTC), 30, True, 30 * 60 * 1000),
        (NOW + timedelta(minutes=15), 0, True, 15 * 60 * 1000),
    ],
)
def test_holder_sees_status_and_calendar_countdown(
    client,
    holder,
    publish_banner_rule,
    expiry,
    days_left,
    show_renewal,
    refresh_after_ms,
):
    publish_banner_rule()
    HouseholdFactory(holder=holder, status=Household.Status.APPROVED, expires_at=expiry)

    response = client.get(URL, headers={"X-Account-Id": str(holder.pk)})

    assert response.status_code == 200
    assert response.json() == {
        "status": "approved",
        "expires_at": expiry.isoformat().replace("+00:00", "Z"),
        "days_left": days_left,
        "show_renewal": show_renewal,
        "refresh_after_ms": refresh_after_ms,
    }
    assert {"no-store", "private"} <= set(response["Cache-Control"].split(", "))


@pytest.mark.parametrize(
    "role", ["admin", "intake_worker", "store_manager", "store_staff"]
)
def test_other_roles_are_refused(client, role):
    store = StoreFactory() if role.startswith("store_") else None
    client.force_login(UserFactory(role=role, store=store))

    response = client.get(URL)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


def test_anonymous_and_inactive_accounts_are_refused(client):
    response = client.get(URL)
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"

    api_client = APIClient()
    api_client.force_authenticate(UserFactory(role="beneficiary", is_active=False))
    assert api_client.get(URL).status_code == 403
