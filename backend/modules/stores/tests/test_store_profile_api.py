# AI contribution: 50% or more AI-generated
"""US-15/#753: ownership, protected fields and API-to-database profile edits."""

from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from modules.accounts import queries as account_queries
from modules.accounts.queries import UserRole
from modules.accounts.tests.factories import UserFactory
from modules.audit.models import AuditEvent
from modules.stores.domain.profile_rules import opening_hours_version
from modules.stores.domain.store_rules import DAYS
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db
URL = "/api/store/profile/"
WEEK = {day: {"open": "09:00", "close": "17:00"} for day in DAYS} | {"sun": None}


@pytest.fixture
def profile():
    store = StoreFactory(opening_hours=WEEK)
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    client = APIClient(HTTP_ACCEPT_LANGUAGE="en")
    client.force_authenticate(manager)
    return client, manager, store


@pytest.mark.parametrize("method", ["get", "patch"])
def test_signed_out_profile_is_401(method):
    response = getattr(APIClient(), method)(URL, {}, format="json")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


# rule: BR-STORE-007
@pytest.mark.parametrize("method", ["get", "patch"])
@pytest.mark.parametrize("role", UserRole.values)
def test_each_profile_method_checks_the_role(role, method):
    store = StoreFactory()
    user = UserFactory(role=role, store=store)
    client = APIClient()
    client.force_authenticate(user)
    response = getattr(client, method)(URL, {}, format="json")
    assert response.status_code == (200 if role == UserRole.STORE_MANAGER else 403)
    assert not AuditEvent.objects.exists()


@pytest.mark.parametrize("method", ["get", "patch"])
def test_inactive_manager_is_refused(profile, method):
    client, manager, _ = profile
    manager.is_active = False
    assert getattr(client, method)(URL, {}, format="json").status_code == 403


@pytest.mark.parametrize("method", ["get", "patch"])
def test_unassigned_manager_is_refused(profile, method):
    client, manager, _ = profile
    manager.store_id = None
    assert getattr(client, method)(URL, {}, format="json").status_code == 403


@pytest.mark.parametrize("method", ["get", "patch"])
def test_missing_assigned_store_is_404(profile, method, monkeypatch):
    client, manager, _ = profile
    manager.store_id = uuid4()
    monkeypatch.setattr(
        account_queries,
        "store_manager_assignment",
        lambda *args, **kwargs: manager.store_id,
    )
    response = getattr(client, method)(URL, {}, format="json")
    assert response.status_code == 404 and response.json()["code"] == "not_found"


def test_get_returns_only_own_profile_identity_and_fields(profile):
    client, _, store = profile
    other = StoreFactory()
    response = client.get(URL, {"store_id": str(other.pk)})
    assert reverse("store-profile") == URL
    assert response.status_code == 200
    assert response.json() == {
        "id": str(store.pk),
        "name": store.name,
        "street_number": store.street_number,
        "street_name": store.street_name,
        "unit": None,
        "city": store.city,
        "postal_code": store.postal_code,
        "phone": store.phone,
        "email": store.email,
        "opening_hours": WEEK | {"notes": None},
        "opening_hours_version": opening_hours_version(store.opening_hours),
        "pickup_instructions": None,
        "is_active": True,
    }


# rule: BR-STORE-007
def test_manager_edits_only_own_store_and_audits_changed_names(profile):
    client, manager, store = profile
    other = StoreFactory()
    login_email = manager.email
    response = client.patch(
        URL,
        {
            "phone": " +1 (514) 555-0123 ",
            "email": " CONTACT@EXAMPLE.TEST ",
            "opening_hours": WEEK | {"sat": None},
            "pickup_instructions": " Side door ",
        },
        format="json",
    )
    assert response.status_code == 200
    store.refresh_from_db()
    other.refresh_from_db()
    manager.refresh_from_db()
    assert store.phone == "+15145550123" and store.email == "contact@example.test"
    assert store.opening_hours == WEEK | {"sat": None}
    assert store.pickup_instructions == "Side door"
    assert manager.email == login_email
    assert other.phone == "+15145550100" and other.pickup_instructions is None
    event = AuditEvent.objects.get(target_type="store", action="update")
    assert event.actor_id == manager.pk and event.target_id == str(store.pk)
    assert event.metadata == {"fields": "email,opening_hours,phone,pickup_instructions"}


# rule: BR-STORE-007
@pytest.mark.parametrize(
    "field",
    [
        "id",
        "store",
        "store_id",
        "name",
        "street_number",
        "street_name",
        "unit",
        "city",
        "postal_code",
        "is_active",
        "is_badr",
        "application",
        "updated_at",
        "unknown",
    ],
)
def test_profile_refuses_protected_or_unknown_fields_atomically(profile, field):
    client, _, store = profile
    response = client.patch(
        URL, {"phone": "+15145550123", field: "changed"}, format="json"
    )
    assert response.status_code == 400 and field in response.json()["fields"]
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


@pytest.mark.parametrize(
    "changes,field",
    [
        ({"phone": ""}, "phone"),
        ({"phone": None}, "phone"),
        ({"phone": "+447911123456"}, "phone"),
        ({"phone": "+10145550123"}, "phone"),
        ({"email": ""}, "email"),
        ({"email": "not-an-email"}, "email"),
        ({"email": "x" * 255}, "email"),
        ({"pickup_instructions": "x" * 301}, "pickup_instructions"),
    ],
)
def test_invalid_profile_values_do_not_persist(profile, changes, field):
    client, _, store = profile
    response = client.patch(URL, changes, format="json")
    assert response.status_code == 400 and field in response.json()["fields"]
    store.refresh_from_db()
    assert store.phone == "+15145550100" and store.pickup_instructions is None
    assert not AuditEvent.objects.exists()


# rule: BR-STORE-006
@pytest.mark.parametrize(
    "hours",
    [
        {},
        {"mon": WEEK["mon"]},
        {day: None for day in DAYS},
        None,
        [],
        WEEK | {"holiday": None},
        WEEK | {"notes": "Injected"},
        WEEK | {"mon": {"open": "24:00", "close": "23:59"}},
        WEEK | {"mon": {"open": "09:00", "close": "09:00"}},
        WEEK | {"mon": {"open": "17:00", "close": "09:00"}},
        WEEK | {"mon": {"open": "09:00", "close": "17:00", "extra": "x"}},
    ],
)
def test_invalid_hours_are_refused_without_silently_dropping_keys(profile, hours):
    client, _, store = profile
    response = client.patch(URL, {"opening_hours": hours}, format="json")
    assert response.status_code == 400 and "opening_hours" in response.json()["fields"]
    store.refresh_from_db()
    assert store.opening_hours == WEEK and not AuditEvent.objects.exists()


@pytest.mark.parametrize("instructions", [None, "", "   "])
def test_profile_can_clear_optional_instructions(profile, instructions):
    client, _, store = profile
    store.pickup_instructions = "Old instructions"
    store.save()
    response = client.patch(URL, {"pickup_instructions": instructions}, format="json")
    assert (
        response.status_code == 200 and response.json()["pickup_instructions"] is None
    )
    store.refresh_from_db()
    assert store.pickup_instructions is None


def test_profile_accepts_instruction_boundary_and_one_open_day(profile):
    client, _, _ = profile
    week = dict.fromkeys(DAYS) | {"mon": {"open": "00:00", "close": "23:59"}}
    response = client.patch(
        URL, {"pickup_instructions": "x" * 300, "opening_hours": week}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["pickup_instructions"] == "x" * 300
    assert response.json()["opening_hours"] == week | {"notes": None}


def test_profile_accepts_email_at_the_model_length_boundary(profile):
    client, _, store = profile
    email = "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 61
    assert len(email) == 254
    response = client.patch(URL, {"email": email}, format="json")
    assert response.status_code == 200
    store.refresh_from_db()
    assert store.email == email


@pytest.mark.parametrize(
    "hours",
    [
        {},
        {"notes": "Lun-ven 9h-17h"},
        {"monday": "09:00-17:00"},
        {"mon": [["09:00", "17:00"]]},
    ],
)
def test_get_and_contact_only_patch_tolerate_legacy_hours(profile, hours):
    client, _, store = profile
    store.opening_hours = hours
    store.save()
    assert client.get(URL).status_code == 200
    response = client.patch(URL, {"phone": "514-555-0123"}, format="json")
    assert response.status_code == 200
    store.refresh_from_db()
    assert store.opening_hours == hours


# rule: BR-STORE-006
@pytest.mark.parametrize(
    "hours,notes",
    [
        ("Weekdays 9 to 5", "Weekdays 9 to 5"),
        ({"monday": "09:00-17:00"}, "monday: 09:00-17:00"),
        ({"mon": [["09:00", "17:00"]]}, "mon: 09:00–17:00"),
        (
            {"notes": "Original notes", "monday": "09:00-17:00"},
            "Original notes",
        ),
    ],
)
def test_replacing_legacy_hours_preserves_the_displayed_notes(profile, hours, notes):
    client, _, store = profile
    store.opening_hours = hours
    store.save(update_fields=["opening_hours"])
    assert client.get(URL).json()["opening_hours"]["notes"] == notes

    response = client.patch(URL, {"opening_hours": WEEK}, format="json")

    assert response.status_code == 200
    assert response.json()["opening_hours"] == WEEK | {"notes": notes}
    store.refresh_from_db()
    assert store.opening_hours == WEEK | {"notes": notes}


def test_profile_keeps_approval_notes_and_allows_deactivated_store(profile):
    client, _, store = profile
    store.opening_hours = {"notes": "Lun-ven 9h-17h"}
    store.is_active = False
    store.save()
    assert client.get(URL).json()["is_active"] is False
    response = client.patch(URL, {"opening_hours": WEEK}, format="json")
    assert response.status_code == 200
    store.refresh_from_db()
    assert store.opening_hours == WEEK | {"notes": "Lun-ven 9h-17h"}
    assert store.is_active is False


def test_manager_cannot_use_admin_edit_endpoint(profile):
    client, _, store = profile
    response = client.patch(
        f"/api/staff/stores/{store.pk}/", {"name": "Changed"}, format="json"
    )
    assert response.status_code == 403
    store.refresh_from_db()
    assert store.name != "Changed"


def test_stale_account_header_cannot_write_to_the_new_session_store(profile):
    client, _, store = profile
    other = UserFactory(role=UserRole.STORE_MANAGER, store=StoreFactory())
    response = client.patch(
        URL, {"phone": "+15145550123"}, format="json", HTTP_X_ACCOUNT_ID=str(other.pk)
    )
    assert response.status_code == 409 and response.json()["code"] == "account_changed"
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


def test_matching_account_header_allows_the_update(profile):
    client, manager, store = profile
    response = client.patch(
        URL, {"phone": "+15145550123"}, format="json", HTTP_X_ACCOUNT_ID=str(manager.pk)
    )
    assert response.status_code == 200
    store.refresh_from_db()
    assert store.phone == "+15145550123"


# rule: BR-STORE-007
def test_browser_profile_patch_requires_csrf(profile):
    _, manager, store = profile
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(manager)
    response = client.patch(URL, {"phone": "+15145550123"}, format="json")
    assert response.status_code == 403
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


def test_profile_permission_error_is_localized():
    store = StoreFactory()
    staff = UserFactory(role=UserRole.STORE_STAFF, store=store)
    client = APIClient(HTTP_ACCEPT_LANGUAGE="fr")
    client.force_authenticate(staff)
    response = client.get(URL)
    assert response.status_code == 403
    assert response.json()["message"] == (
        "Seul un responsable de commerce peut gérer le profil de son commerce."
    )


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_profile_methods_are_limited(profile, method):
    client, _, _ = profile
    assert getattr(client, method)(URL, {}, format="json").status_code == 405
