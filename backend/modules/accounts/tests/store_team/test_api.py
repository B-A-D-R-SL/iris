# AI contribution: 50% or more AI-generated
"""US-06/#767: own-store team reads, strict invitations and staff removal."""

from typing import Any
from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from modules.accounts.models import Invitation, User
from modules.accounts.queries import UserRole
from modules.accounts.tests.store_team.helpers import (
    INVITE,
    URL,
    make_store,
    make_user,
    member_url,
    request,
)
from modules.audit.models import AuditEvent
from modules.notifications.models import EmailLog

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("method", ["get", "post", "delete"])
def test_anonymous_team_requests_are_refused(method: str) -> None:
    response = request(APIClient(), method)
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


# rule: BR-TEAM-001
@pytest.mark.parametrize(
    "role", ["admin", "intake_worker", "beneficiary", "store_staff"]
)
@pytest.mark.parametrize("method", ["get", "post", "delete"])
def test_other_roles_cannot_read_or_change_team(
    team: Any, role: str, method: str
) -> None:
    team.client.force_authenticate(make_user(role=role, store=team.store))
    response = request(team.client, method)
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"
    assert not Invitation.objects.exists() and not AuditEvent.objects.exists()


@pytest.mark.parametrize("attribute,value", [("is_active", False), ("store_id", None)])
@pytest.mark.parametrize("method", ["get", "post", "delete"])
def test_inactive_or_unassigned_manager_is_refused(
    team: Any, attribute: str, value: Any, method: str
) -> None:
    setattr(team.manager, attribute, value)
    response = request(team.client, method)
    assert response.status_code == 403
    assert not Invitation.objects.exists() and not AuditEvent.objects.exists()


# rule: BR-TEAM-001
def test_get_lists_only_active_own_store_members_with_safe_fields(team: Any) -> None:
    staff = make_user(role="store_staff", store=team.store)
    colleague = make_user(role="store_manager", store=team.store)
    make_user(role="store_staff", store=team.store, is_active=False)
    foreign = make_user(role="store_staff", store=make_store())
    response = team.client.get(URL, {"store_id": str(foreign.store_id)})
    assert reverse("store-team") == URL
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "store_id",
        "members",
        "invitable_roles",
        "pending_invitations",
    }
    assert body["pending_invitations"] == []
    assert body["invitable_roles"] == ["store_staff", "store_manager"]
    assert body["store_id"] == str(team.store.pk)
    expected = [team.manager, staff, colleague]
    assert {member["id"] for member in body["members"]} == {
        str(user.pk) for user in expected
    }
    for user in expected:
        assert next(row for row in body["members"] if row["id"] == str(user.pk)) == {
            "id": str(user.pk),
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "role": user.role,
            "can_remove": user.role == "store_staff",
        }
    assert not AuditEvent.objects.exists()


# rule: BR-TEAM-001
@pytest.mark.parametrize("role", ["store_staff", "store_manager"])
def test_invitation_normalizes_identity_and_assigns_only_callers_store(
    team: Any, role: str
) -> None:
    response = team.client.post(
        URL,
        INVITE
        | {
            "first_name": "  Generated  ",
            "last_name": " Example ",
            "email": " NEW@EXAMPLE.TEST ",
            "role": role,
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.json() == {"created": True, "delivery": "pending"}
    invitation = Invitation.objects.get()
    assert invitation.email == "new@example.test"
    assert invitation.first_name == "Generated" and invitation.last_name == "Example"
    assert invitation.role == role and invitation.store_id == team.store.pk
    assert invitation.invited_by_id == team.manager.pk
    assert invitation.accepted_at is None and invitation.household_id is None
    assert not User.objects.filter(email=invitation.email).exists()


@pytest.mark.parametrize("field", ["first_name", "last_name", "email", "role"])
def test_invitation_requires_every_field(team: Any, field: str) -> None:
    data = {key: value for key, value in INVITE.items() if key != field}
    response = team.client.post(URL, data, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["fields"]
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("first_name", ""),
        ("first_name", " " * 3),
        ("first_name", "x" * 101),
        ("last_name", None),
        ("last_name", "x" * 101),
        ("email", "bad-address"),
        ("email", "x" * 255),
        ("email", None),
        ("role", "admin"),
        ("role", "intake_worker"),
        ("role", "beneficiary"),
        ("role", "other"),
        ("language", "other"),
    ],
)
def test_invalid_invitation_cannot_create_partial_business_records(
    team: Any, field: str, value: Any
) -> None:
    response = team.client.post(URL, INVITE | {field: value}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["fields"]
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()
    assert not AuditEvent.objects.exists()


# rule: BR-TEAM-001
@pytest.mark.parametrize(
    "field",
    [
        "store",
        "store_id",
        "invited_by",
        "household_id",
        "is_active",
        "is_staff",
        "token",
        "unknown",
    ],
)
def test_invitation_rejects_unknown_and_protected_fields(team: Any, field: str) -> None:
    response = team.client.post(URL, INVITE | {field: str(uuid4())}, format="json")
    assert response.status_code == 400
    assert field in response.json()["fields"]
    assert not Invitation.objects.exists() and not AuditEvent.objects.exists()


def test_invitation_accepts_documented_name_and_email_boundaries(team: Any) -> None:
    email = "a" * 64 + "@" + "b" * 63 + "." + "c" * 63 + "." + "d" * 61
    response = team.client.post(
        URL,
        INVITE | {"first_name": "A" * 100, "last_name": "B" * 100, "email": email},
        format="json",
    )
    assert response.status_code == 201
    invitation = Invitation.objects.get()
    assert invitation.first_name == "A" * 100 and invitation.last_name == "B" * 100
    assert invitation.email == email


# rule: BR-INV-003
@pytest.mark.parametrize("is_active", [True, False])
def test_confirmed_existing_email_is_refused_without_reactivation(
    team: Any, is_active: bool
) -> None:
    existing = make_user(email=INVITE["email"], is_active=is_active)
    response = team.client.post(
        URL, INVITE | {"email": existing.email.upper()}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "email_already_registered"
    existing.refresh_from_db()
    assert existing.is_active == is_active and existing.role == UserRole.BENEFICIARY
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()


# rule: BR-TEAM-002
def test_remove_soft_deactivates_staff_once_and_preserves_identity(team: Any) -> None:
    staff = make_user(role="store_staff", store=team.store)
    identity = (staff.email, staff.password, staff.role, staff.store_id)
    assert reverse("store-team-member", kwargs={"member_id": staff.pk}) == member_url(
        staff.pk
    )
    assert team.client.delete(member_url(staff.pk)).status_code == 204
    staff.refresh_from_db()
    assert not staff.is_active
    assert (staff.email, staff.password, staff.role, staff.store_id) == identity
    timestamp = staff.updated_at
    event = AuditEvent.objects.get(action="deactivate", target_type="user")
    assert event.actor_id == team.manager.pk and event.target_id == str(staff.pk)
    assert event.metadata == {}
    assert team.client.delete(member_url(staff.pk)).status_code == 204
    staff.refresh_from_db()
    assert staff.updated_at == timestamp and AuditEvent.objects.count() == 1
    assert str(staff.pk) not in {
        row["id"] for row in team.client.get(URL).json()["members"]
    }


# rule: BR-TEAM-002
@pytest.mark.parametrize("target", ["self", "other-manager"])
def test_removal_cannot_deactivate_any_store_manager(team: Any, target: str) -> None:
    manager = (
        team.manager
        if target == "self"
        else make_user(role="store_manager", store=team.store)
    )
    response = team.client.delete(member_url(manager.pk))
    assert response.status_code == 403
    assert response.json()["code"] == "member_not_removable"
    manager.refresh_from_db()
    assert manager.is_active and not AuditEvent.objects.exists()


@pytest.mark.parametrize("target", ["foreign-staff", "missing"])
def test_removal_does_not_disclose_or_modify_another_store(
    team: Any, target: str
) -> None:
    foreign = make_user(role="store_staff", store=make_store())
    response = team.client.delete(
        member_url(foreign.pk if target == "foreign-staff" else uuid4())
    )
    assert response.status_code == 404 and response.json()["code"] == "not_found"
    foreign.refresh_from_db()
    assert foreign.is_active and not AuditEvent.objects.exists()


@pytest.mark.parametrize("method", ["post", "delete"])
@pytest.mark.parametrize(
    "header,code",
    [("HTTP_X_ACCOUNT_ID", "account_changed"), ("HTTP_X_STORE_ID", "store_changed")],
)
def test_stale_browser_preconditions_refuse_writes_before_any_effect(
    team: Any, method: str, header: str, code: str
) -> None:
    staff = make_user(role="store_staff", store=team.store)
    headers = {header: str(uuid4())}
    response = (
        team.client.post(URL, INVITE, format="json", **headers)
        if method == "post"
        else team.client.delete(member_url(staff.pk), **headers)
    )
    assert response.status_code == 409 and response.json()["code"] == code
    staff.refresh_from_db()
    assert staff.is_active and not Invitation.objects.exists()
    assert not EmailLog.objects.exists() and not AuditEvent.objects.exists()


def test_matching_browser_preconditions_allow_the_invitation(team: Any) -> None:
    response = team.client.post(
        URL,
        INVITE,
        format="json",
        HTTP_X_ACCOUNT_ID=str(team.manager.pk).upper(),
        HTTP_X_STORE_ID=str(team.store.pk).upper(),
    )
    assert response.status_code == 201
    assert Invitation.objects.get().store_id == team.store.pk


@pytest.mark.parametrize(
    "header,code",
    [("HTTP_X_ACCOUNT_ID", "account_changed"), ("HTTP_X_STORE_ID", "store_changed")],
)
def test_stale_team_read_is_refused_without_returning_members(
    team: Any, header: str, code: str
) -> None:
    response = team.client.get(URL, **{header: str(uuid4())})
    assert response.status_code == 409
    assert response.json()["code"] == code and "members" not in response.json()


def test_real_session_mutations_require_csrf(team: Any) -> None:
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(team.manager)
    response = client.post(URL, INVITE, format="json")
    assert response.status_code == 403
    assert not Invitation.objects.exists() and not AuditEvent.objects.exists()


def test_permission_failure_has_french_feedback(team: Any) -> None:
    team.client.force_authenticate(make_user(role="store_staff", store=team.store))
    response = team.client.get(URL, HTTP_ACCEPT_LANGUAGE="fr")
    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"
    assert response.json()["message"] == (
        "Seul un gestionnaire de magasin peut gérer l'équipe de son magasin."
    )


def test_invitation_role_error_has_french_feedback(team: Any) -> None:
    response = team.client.post(
        URL, INVITE | {"role": "admin"}, format="json", HTTP_ACCEPT_LANGUAGE="fr"
    )
    assert response.status_code == 400
    assert response.json()["fields"] == {
        "role": ["Choisissez employé de magasin ou gestionnaire de magasin."]
    }
    assert not Invitation.objects.exists()


@pytest.mark.parametrize("role", ["admin", "intake_worker", "beneficiary"])
def test_removal_hides_accounts_outside_the_store_team(team: Any, role: str) -> None:
    account = make_user(role=role, store=team.store)
    response = team.client.delete(member_url(account.pk))
    assert response.status_code == 404 and response.json()["code"] == "not_found"
    account.refresh_from_db()
    assert account.is_active and not AuditEvent.objects.exists()
