# AI contribution: 50% or more AI-generated
"""US-15: stale assignments and full-week drafts never overwrite newer data."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from modules.accounts import queries as account_queries
from modules.accounts.queries import UserRole
from modules.accounts.tests.factories import UserFactory
from modules.audit.models import AuditEvent
from modules.stores import services
from modules.stores.domain.store_rules import DAYS
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db
URL = "/api/store/profile/"
WEEK = {day: {"open": "09:00", "close": "17:00"} for day in DAYS} | {"sun": None}


@pytest.fixture
def editor():
    store = StoreFactory(opening_hours=WEEK)
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    client = APIClient(HTTP_ACCEPT_LANGUAGE="en")
    client.force_authenticate(manager)
    return client, manager, store


def _headers(profile, manager):
    return {
        "HTTP_X_ACCOUNT_ID": str(manager.pk),
        "HTTP_X_STORE_ID": profile["id"],
        "HTTP_X_OPENING_HOURS_VERSION": profile["opening_hours_version"],
    }


@pytest.mark.parametrize("refresh_authentication", [False, True])
def test_same_account_store_reassignment_refuses_original_draft(
    editor, refresh_authentication
):
    client, manager, original = editor
    baseline = client.get(URL).json()
    other = StoreFactory(phone="+15145550199")
    get_user_model().objects.filter(pk=manager.pk).update(store=other)
    if refresh_authentication:
        manager.refresh_from_db()

    response = client.patch(
        URL, {"phone": "+15145550123"}, format="json", **_headers(baseline, manager)
    )

    assert response.status_code == 409 and response.json()["code"] == "store_changed"
    original.refresh_from_db()
    other.refresh_from_db()
    assert original.phone == "+15145550100" and other.phone == "+15145550199"
    assert not AuditEvent.objects.exists()


@pytest.mark.parametrize(
    "changes", [{"is_active": False}, {"role": UserRole.STORE_STAFF}]
)
def test_save_rechecks_database_authorization_instead_of_cached_user(editor, changes):
    client, manager, store = editor
    get_user_model().objects.filter(pk=manager.pk).update(**changes)

    response = client.patch(URL, {"phone": "+15145550123"}, format="json")

    assert (
        response.status_code == 403 and response.json()["code"] == "permission_denied"
    )
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


def test_admin_friday_edit_survives_stale_manager_monday_edit(editor):
    client, manager, store = editor
    baseline = client.get(URL).json()
    friday = WEEK | {"fri": {"open": "10:00", "close": "18:00"}}
    services.update_store(
        store.pk, {"opening_hours": friday}, UserFactory(role=UserRole.ADMIN)
    )
    store.refresh_from_db()
    timestamp = store.updated_at
    events = AuditEvent.objects.count()
    stale = WEEK | {"mon": {"open": "08:00", "close": "16:00"}}

    response = client.patch(
        URL, {"opening_hours": stale}, format="json", **_headers(baseline, manager)
    )

    assert (
        response.status_code == 409
        and response.json()["code"] == "opening_hours_changed"
    )
    store.refresh_from_db()
    assert store.opening_hours == friday and store.updated_at == timestamp
    assert AuditEvent.objects.count() == events


def test_current_hours_version_allows_new_week_and_returns_updated_token(editor):
    client, manager, store = editor
    baseline = client.get(URL).json()
    changed = WEEK | {"mon": {"open": "08:00", "close": "16:00"}}
    response = client.patch(
        URL, {"opening_hours": changed}, format="json", **_headers(baseline, manager)
    )
    assert response.status_code == 200
    assert response.json()["opening_hours_version"] != baseline["opening_hours_version"]
    store.refresh_from_db()
    assert store.opening_hours == changed
    assert (
        client.get(URL).json()["opening_hours_version"]
        == response.json()["opening_hours_version"]
    )


def test_contact_only_save_ignores_old_hours_token_and_keeps_new_schedule(editor):
    client, manager, store = editor
    baseline = client.get(URL).json()
    friday = WEEK | {"fri": {"open": "10:00", "close": "18:00"}}
    services.update_store(
        store.pk, {"opening_hours": friday}, UserFactory(role=UserRole.ADMIN)
    )
    current = client.get(URL).json()

    response = client.patch(
        URL, {"phone": "+15145550123"}, format="json", **_headers(baseline, manager)
    )

    assert response.status_code == 200
    assert response.json()["opening_hours_version"] == current["opening_hours_version"]
    store.refresh_from_db()
    assert store.phone == "+15145550123" and store.opening_hours == friday


def test_direct_service_checks_store_and_hours_preconditions(editor):
    _, manager, store = editor
    other = StoreFactory()
    with pytest.raises(services.StoreProfileChanged):
        services.update_store_profile(
            {"phone": "+15145550123"}, manager, expected_store_id=str(other.pk)
        )
    with pytest.raises(services.OpeningHoursChanged):
        services.update_store_profile(
            {"opening_hours": WEEK},
            manager,
            expected_store_id=str(store.pk),
            expected_hours_version="stale",
        )
    store.refresh_from_db()
    assert store.phone == "+15145550100" and store.opening_hours == WEEK
    assert not AuditEvent.objects.exists()


def test_assignment_query_reads_current_database_state_with_or_without_lock(editor):
    _, manager, original = editor
    assert account_queries.store_manager_assignment(manager.pk) == original.pk
    replacement = StoreFactory()
    get_user_model().objects.filter(pk=manager.pk).update(store=replacement)
    assert (
        account_queries.store_manager_assignment(manager.pk, lock=True)
        == replacement.pk
    )
