# AI contribution: 50% or more AI-generated
"""US-27: only the holder sees the file, with its Montréal expiry countdown."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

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
    publish_banner_rule(7, effective_from=NOW + timedelta(minutes=45))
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


# rule: BR-HH-HOME-002
def test_banner_uses_the_rule_effective_when_the_screen_is_read(
    client, holder, publish_banner_rule, monkeypatch
):
    future = NOW + timedelta(days=1)
    publish_banner_rule(7)
    publish_banner_rule(30, effective_from=future)
    HouseholdFactory(
        holder=holder,
        status=Household.Status.APPROVED,
        expires_at=datetime(2026, 11, 30, 5, 15, tzinfo=UTC),
    )

    before = client.get(URL)
    assert before.status_code == 200
    assert before.json()["days_left"] == 30
    assert before.json()["show_renewal"] is False

    monkeypatch.setattr(timezone, "now", lambda: future)
    after = client.get(URL)
    assert after.status_code == 200
    assert after.json()["days_left"] == 29
    assert after.json()["show_renewal"] is True


# rule: BR-HH-HOME-002
def test_home_refreshes_at_the_next_scheduled_renewal_rule(
    client, holder, publish_banner_rule, monkeypatch
):
    activation = NOW + timedelta(minutes=10)
    publish_banner_rule(7)
    publish_banner_rule(7, effective_from=NOW + timedelta(minutes=45))
    publish_banner_rule(30, effective_from=activation)
    HouseholdFactory(
        holder=holder,
        status=Household.Status.APPROVED,
        expires_at=datetime(2026, 11, 20, 5, tzinfo=UTC),
    )

    before = client.get(URL)
    assert before.status_code == 200
    assert before.json()["days_left"] == 20
    assert before.json()["show_renewal"] is False
    assert before.json()["refresh_after_ms"] == 10 * 60 * 1000

    monkeypatch.setattr(timezone, "now", lambda: activation)
    after = client.get(URL)
    assert after.status_code == 200
    assert after.json()["days_left"] == 20
    assert after.json()["show_renewal"] is True
    assert after.json()["refresh_after_ms"] == 20 * 60 * 1000


# rule: BR-HH-HOME-002
def test_missing_banner_rule_does_not_hide_the_file_status(client, holder, caplog):
    HouseholdFactory(
        holder=holder,
        status=Household.Status.APPROVED,
        expires_at=NOW + timedelta(days=2),
    )

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "status": "approved",
        "expires_at": "2026-11-03T03:30:00Z",
        "days_left": 2,
        "show_renewal": False,
        "refresh_after_ms": 30 * 60 * 1000,
    }
    record = next(
        record for record in caplog.records if record.name == "iris.households"
    )
    assert record.event == "household_renewal_rule_unavailable"


# rule: BR-HH-HOME-002
def test_expired_approval_shows_renewal_needed_without_changing_file(client, holder):
    file = HouseholdFactory(
        holder=holder, status=Household.Status.APPROVED, expires_at=NOW
    )

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "status": "renewal_needed",
        "expires_at": "2026-11-01T03:30:00Z",
        "days_left": 0,
        "show_renewal": False,
        "refresh_after_ms": None,
    }
    file.refresh_from_db()
    assert file.status == Household.Status.APPROVED


# rule: BR-HH-HOME-002
@pytest.mark.parametrize(
    ("expiry_offset", "days_left", "refresh_after_ms"),
    [(3, 3, 30 * 60 * 1000), (-3, 0, None)],
)
def test_suspended_files_keep_the_expiry_but_do_not_get_the_banner(
    client, holder, publish_banner_rule, expiry_offset, days_left, refresh_after_ms
):
    publish_banner_rule()
    HouseholdFactory(
        holder=holder,
        status=Household.Status.SUSPENDED,
        expires_at=NOW + timedelta(days=expiry_offset),
    )

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json()["status"] == "suspended"
    assert response.json()["days_left"] == days_left
    assert response.json()["show_renewal"] is False
    assert response.json()["refresh_after_ms"] == refresh_after_ms


@pytest.mark.parametrize(
    "status", [Household.Status.SUBMITTED, Household.Status.APPROVED]
)
def test_file_without_expiry_still_shows_status(client, holder, status):
    HouseholdFactory(holder=holder, status=status)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "status": status,
        "expires_at": None,
        "days_left": None,
        "show_renewal": False,
        "refresh_after_ms": None,
    }


# rule: BR-HH-HOME-001
def test_query_parameters_cannot_select_another_household(client, holder):
    other = HouseholdFactory(holder=UserFactory(role="beneficiary"))
    response = client.get(URL, {"id": str(other.pk)})
    assert response.status_code == 404
    assert response.json()["code"] == "household_not_linked"


# rule: BR-HH-HOME-001
def test_anonymized_file_is_unavailable_to_its_former_holder(client, holder):
    HouseholdFactory(holder=holder, anonymized_at=NOW)
    response = client.get(URL)
    assert response.status_code == 404
    assert response.json()["code"] == "household_not_linked"


# rule: BR-HH-HOME-001
def test_account_header_accepts_uppercase_uuid(client):
    holder = UserFactory(
        id=UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"), role="beneficiary"
    )
    client.force_login(holder)
    HouseholdFactory(holder=holder, status=Household.Status.SUBMITTED)

    response = client.get(URL, headers={"X-Account-Id": str(holder.pk).upper()})

    assert response.status_code == 200
    assert response.json()["status"] == "submitted"


# rule: BR-HH-HOME-001
@pytest.mark.parametrize("account_header", ["not-a-uuid", ""])
def test_malformed_account_header_refuses_the_current_holders_file(
    client, holder, account_header
):
    HouseholdFactory(holder=holder)

    response = client.get(URL, headers={"X-Account-Id": account_header})

    assert response.status_code == 409
    assert response.json()["code"] == "account_changed"


# rule: BR-HH-HOME-001
def test_mismatched_account_header_refuses_the_current_holders_file(client, holder):
    HouseholdFactory(holder=holder)
    other = UserFactory(role="beneficiary")

    response = client.get(
        URL, headers={"X-Account-Id": str(other.pk), "Accept-Language": "en"}
    )

    assert response.status_code == 409
    assert response.json() == {
        "code": "account_changed",
        "message": "The request was refused.",
        "fields": {},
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
