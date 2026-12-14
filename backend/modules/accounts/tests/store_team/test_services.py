# AI contribution: 50% or more AI-generated
"""US-06 direct boundaries: current authorization, pending links and audit rollback."""

from datetime import timedelta
from hashlib import sha256
from typing import Any

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.utils import timezone

from modules.accounts import services, team_services
from modules.accounts.models import (
    PENDING_STORE_INVITATION_CONSTRAINT,
    Invitation,
    User,
)
from modules.accounts.tests.store_team.helpers import (
    INVITE,
    URL,
    make_store,
    make_user,
    member_url,
)
from modules.audit import services as audit_services
from modules.audit.models import AuditEvent
from modules.notifications.models import EmailLog

pytestmark = pytest.mark.django_db


def invite(team: Any, **changes: Any) -> None:
    team_services.invite_store_team_member(manager=team.manager, **(INVITE | changes))


# rule: BR-TEAM-001
@pytest.mark.parametrize(
    "field,value",
    [
        ("first_name", 42),
        ("first_name", "  "),
        ("last_name", "x" * 101),
        ("email", None),
        ("email", "invalid-address"),
        ("role", "admin"),
    ],
)
def test_direct_invitation_service_validates_its_callers_input(
    team: Any, field: str, value: Any
) -> None:
    with pytest.raises(ValidationError) as caught:
        invite(team, **{field: value})
    assert field in caught.value.message_dict
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()
    assert not AuditEvent.objects.exists()


# rule: BR-TEAM-001
@pytest.mark.parametrize(
    "changes", [{"is_active": False}, {"role": "store_staff"}, {"role": "admin"}]
)
def test_service_rechecks_a_stale_managers_current_authorization(
    team: Any, changes: dict[str, Any]
) -> None:
    User.objects.filter(pk=team.manager.pk).update(**changes)
    with pytest.raises(PermissionDenied):
        invite(team)
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()
    assert not AuditEvent.objects.exists()


# rule: BR-TEAM-003
def test_live_pending_email_is_case_insensitive_and_scoped_to_own_store(
    team: Any,
) -> None:
    invite(team)
    before = Invitation.objects.values().get()
    response = team.client.post(
        URL, INVITE | {"email": INVITE["email"].upper()}, format="json"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "invitation_pending"
    assert Invitation.objects.values().get() == before
    assert EmailLog.objects.count() == 1 and AuditEvent.objects.count() == 1


# rule: BR-TEAM-003
def test_database_refuses_a_competing_store_invitation_with_different_email_case(
    team: Any,
) -> None:
    invite(team)
    existing = Invitation.objects.get()
    with (
        pytest.raises(IntegrityError, match=PENDING_STORE_INVITATION_CONSTRAINT),
        transaction.atomic(),
    ):
        Invitation.objects.create(
            **(INVITE | {"email": INVITE["email"].upper(), "role": "store_manager"}),
            store_id=existing.store_id,
            token_hash=sha256(b"generated-duplicate-invitation-token").hexdigest(),
            expires_at=existing.expires_at,
        )
    assert Invitation.objects.get().pk == existing.pk


# rule: BR-TEAM-003
def test_database_refuses_to_release_a_store_slot_before_expiry(team: Any) -> None:
    invite(team)
    with (
        pytest.raises(IntegrityError, match="accounts_invitation_release_after_expiry"),
        transaction.atomic(),
    ):
        Invitation.objects.update(store_slot_released_at=timezone.now())
    assert Invitation.objects.get().store_slot_released_at is None


# rule: BR-TEAM-003
def test_another_stores_pending_invitation_cannot_block_own_store(team: Any) -> None:
    other = make_store()
    services.create_invitation(
        email=INVITE["email"],
        first_name=INVITE["first_name"],
        last_name=INVITE["last_name"],
        role=INVITE["role"],
        store=other,
        invited_by=team.manager,
    )
    invite(team)
    assert set(Invitation.objects.values_list("store_id", flat=True)) == {
        team.store.pk,
        other.pk,
    }
    assert EmailLog.objects.count() == 1


# rule: BR-INV-001
# rule: BR-TEAM-003
def test_expired_pending_invitation_does_not_prevent_a_fresh_link(team: Any) -> None:
    invite(team)
    old = Invitation.objects.get()
    Invitation.objects.filter(pk=old.pk).update(expires_at=timezone.now())
    invite(team)
    assert Invitation.objects.count() == 2
    old.refresh_from_db()
    fresh = Invitation.objects.exclude(pk=old.pk).get()
    assert old.store_slot_released_at == timezone.now()
    assert fresh.expires_at == timezone.now() + timedelta(days=7)
    assert fresh.token_hash != old.token_hash


# rule: BR-TEAM-004
@pytest.mark.parametrize("operation", ["invite", "remove"])
def test_audit_failure_rolls_back_the_business_write_and_queued_email(
    team: Any,
    operation: str,
    monkeypatch: pytest.MonkeyPatch,
    email_jobs: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    staff = make_user(role="store_staff", store=team.store)

    def unavailable(*args: Any, **kwargs: Any) -> None:
        raise DatabaseError("generated audit failure")

    monkeypatch.setattr(audit_services, "record", unavailable)
    with django_capture_on_commit_callbacks(execute=True), pytest.raises(DatabaseError):
        if operation == "invite":
            invite(team)
        else:
            team_services.remove_store_team_member(
                manager=team.manager, member_id=staff.pk
            )
    staff.refresh_from_db()
    assert staff.is_active and not Invitation.objects.exists()
    assert not EmailLog.objects.exists() and not AuditEvent.objects.exists()
    assert email_jobs == []


def test_service_cannot_remove_another_stores_staff(team: Any) -> None:
    staff = make_user(role="store_staff", store=make_store())
    with pytest.raises(User.DoesNotExist):
        team_services.remove_store_team_member(manager=team.manager, member_id=staff.pk)
    staff.refresh_from_db()
    assert staff.is_active and not AuditEvent.objects.exists()


def test_store_precondition_is_rechecked_against_current_assignment(team: Any) -> None:
    original_store = team.store.pk
    User.objects.filter(pk=team.manager.pk).update(store=make_store())
    response = team.client.post(
        URL, INVITE, format="json", HTTP_X_STORE_ID=str(original_store)
    )
    assert response.status_code == 409 and response.json()["code"] == "store_changed"
    assert not Invitation.objects.exists() and not EmailLog.objects.exists()


def test_unsupported_collection_write_methods_do_not_change_members(team: Any) -> None:
    staff = make_user(role="store_staff", store=team.store)
    for method in ("put", "patch", "delete"):
        assert getattr(team.client, method)(URL, {}, format="json").status_code == 405
    staff.refresh_from_db()
    assert staff.is_active and not Invitation.objects.exists()


def test_matching_store_and_account_headers_allow_staff_removal(team: Any) -> None:
    staff = make_user(role="store_staff", store=team.store)
    response = team.client.delete(
        member_url(staff.pk),
        HTTP_X_ACCOUNT_ID=str(team.manager.pk),
        HTTP_X_STORE_ID=str(team.store.pk),
    )
    assert response.status_code == 204
    staff.refresh_from_db()
    assert not staff.is_active


@pytest.mark.parametrize(
    ("header", "field"),
    [("HTTP_X_ACCOUNT_ID", "X-Account-Id"), ("HTTP_X_STORE_ID", "X-Store-Id")],
)
def test_malformed_precondition_is_refused_as_invalid_input(
    team: Any, header: str, field: str
) -> None:
    response = team.client.post(URL, INVITE, format="json", **{header: "not-a-uuid"})
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert response.json()["fields"] == {field: ["Must be a valid UUID."]}
    assert not Invitation.objects.exists() and not AuditEvent.objects.exists()
