# AI contribution: 50% or more AI-generated
"""Store team invitation visibility, delivery outcomes, resend and cancellation."""

from datetime import datetime
from hashlib import sha256
from typing import Any

import pytest
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from modules.accounts import services
from modules.accounts.models import Invitation
from modules.accounts.tests.store_team.helpers import INVITE, URL, make_store, make_user
from modules.accounts.tests.store_team.test_workflow import PASSWORD
from modules.audit import services as audit_services
from modules.audit.models import AuditEvent
from modules.notifications.models import EmailLog

pytestmark = pytest.mark.django_db


def _issue(team: Any, **overrides: str) -> Invitation:
    data = INVITE | overrides
    response = team.client.post(URL, data, format="json")
    assert response.status_code == 201
    assert response.json() == {"created": True, "delivery": "pending"}
    return Invitation.objects.get(
        email=data["email"], store_slot_released_at__isnull=True
    )


def _action_url(invitation: Invitation, action: str) -> str:
    name = (
        "store-team-invitation-resend"
        if action == "resend"
        else "store-team-invitation"
    )
    return reverse(name, kwargs={"invitation_id": invitation.pk})


def _token(job: dict[str, Any]) -> str:
    return str(job["context"]["invitation_url"]).rsplit("/", 1)[-1]


def _accept(token: str) -> Any:
    return APIClient().post(
        "/api/invitations/accept/",
        {"token": token, "password": PASSWORD},
        format="json",
    )


# rule: BR-TEAM-003
def test_team_lists_only_live_own_team_invitations_with_safe_delivery_fields(
    team: Any,
) -> None:
    pending = _issue(team, language="fr", role="store_manager")
    expired = _issue(team, email="expired-member@example.test")
    Invitation.objects.filter(pk=expired.pk).update(expires_at=timezone.now())
    accepted = _issue(team, email="accepted-member@example.test")
    Invitation.objects.filter(pk=accepted.pk).update(accepted_at=timezone.now())
    assert pending.delivery_log_id is not None
    EmailLog.objects.filter(pk=pending.delivery_log_id).update(
        status=EmailLog.Status.SENT, sent_at=timezone.now()
    )

    response = team.client.get(URL)
    assert response.status_code == 200
    [row] = response.json()["pending_invitations"]
    assert datetime.fromisoformat(row.pop("expires_at")) == pending.expires_at
    assert row == {
        "id": str(pending.pk),
        "first_name": pending.first_name,
        "last_name": pending.last_name,
        "email": pending.email,
        "role": "store_manager",
        "language": "fr",
        "delivery": "sent",
    }


# rule: BR-TEAM-003
def test_resend_replaces_pending_token_and_preserves_identity_role_and_language(
    team: Any,
    email_jobs: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        original = _issue(team, role="store_manager", language="fr")
    with django_capture_on_commit_callbacks(execute=True):
        response = team.client.post(_action_url(original, "resend"), {}, format="json")
        assert response.status_code == 201
        assert response.json() == {"created": True, "delivery": "pending"}
    previous_job, replacement_job = email_jobs
    previous_token, replacement_token = _token(previous_job), _token(replacement_job)
    assert previous_token != replacement_token
    original.refresh_from_db()
    assert original.expires_at == original.store_slot_released_at
    replacement = Invitation.objects.exclude(pk=original.pk).get()
    assert replacement.token_hash == sha256(replacement_token.encode()).hexdigest()
    assert (replacement.first_name, replacement.last_name, replacement.email) == (
        original.first_name,
        original.last_name,
        original.email,
    )
    assert replacement.role == original.role
    assert replacement.delivery_log_id is not None
    assert EmailLog.objects.get(pk=replacement.delivery_log_id).language == "fr"
    event = AuditEvent.objects.get(target_id=str(replacement.pk))
    assert (event.action, event.target_type, event.metadata) == (
        "invite",
        "invitation",
        {"role": "store_manager"},
    )
    previous_refusal = _accept(previous_token)
    assert previous_refusal.status_code == 400
    assert previous_refusal.json()["code"] == "invitation_expired"
    assert _accept(replacement_token).status_code == 200
    assert team.client.get(URL).json()["pending_invitations"] == []


# rule: BR-TEAM-003
def test_cancelling_pending_manager_invitation_revokes_link_and_releases_slot(
    team: Any,
    email_jobs: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        original = _issue(team, role="store_manager")
    [job] = email_jobs
    assert team.client.delete(_action_url(original, "cancel")).status_code == 204
    original.refresh_from_db()
    assert original.expires_at == original.store_slot_released_at
    event = AuditEvent.objects.get(target_id=str(original.pk), action="update")
    assert event.target_type == "invitation"
    assert event.metadata == {"operation": "cancel", "role": "store_manager"}
    refusal = _accept(_token(job))
    assert refusal.status_code == 400 and refusal.json()["code"] == "invitation_expired"
    assert team.client.get(URL).json()["pending_invitations"] == []
    assert _issue(team).pk != original.pk


# rule: BR-TEAM-001
@pytest.mark.parametrize("action", ["resend", "cancel"])
@pytest.mark.parametrize("origin", ["foreign_team", "partner_onboarding"])
def test_team_invitation_actions_cannot_operate_on_foreign_or_operator_links(
    team: Any, action: str, origin: str
) -> None:
    if origin == "foreign_team":
        manager = make_user(role="store_manager", store=make_store())
        client = APIClient()
        client.force_authenticate(manager)
        assert client.post(URL, INVITE, format="json").status_code == 201
    else:
        services.create_invitation(
            first_name=INVITE["first_name"],
            last_name=INVITE["last_name"],
            email=INVITE["email"],
            role="store_manager",
            store=team.store,
            invited_by=make_user(role="admin"),
        )
    original = Invitation.objects.get()
    assert team.client.get(URL).json()["pending_invitations"] == []
    url = _action_url(original, action)
    response = (
        team.client.post(url, {}, format="json")
        if action == "resend"
        else team.client.delete(url)
    )
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    assert Invitation.objects.count() == 1
    assert Invitation.objects.get().expires_at == original.expires_at


def test_resend_rejects_changes_to_pending_invitation_identity(team: Any) -> None:
    original = _issue(team)
    response = team.client.post(
        _action_url(original, "resend"), {"role": "store_manager"}, format="json"
    )
    assert response.status_code == 400
    assert "role" in response.json()["fields"]
    assert Invitation.objects.get().role == "store_staff"


def test_immediate_delivery_failure_is_reported_in_create_and_pending_list(
    team: Any, settings: Any
) -> None:
    settings.PUBLIC_APP_ORIGIN = None
    response = team.client.post(URL, INVITE, format="json")
    assert response.status_code == 201
    assert response.json() == {"created": True, "delivery": "failed"}
    [pending] = team.client.get(URL).json()["pending_invitations"]
    assert pending["delivery"] == "failed"
    assert pending["id"] == str(Invitation.objects.get().pk)


# rule: BR-TEAM-004
def test_failed_resend_rolls_back_expiry_and_new_delivery(
    team: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = _issue(team)

    def unavailable(*args: Any, **kwargs: Any) -> None:
        raise DatabaseError("generated audit failure")

    monkeypatch.setattr(audit_services, "record", unavailable)
    with pytest.raises(DatabaseError):
        team.client.post(_action_url(original, "resend"), {}, format="json")
    assert Invitation.objects.count() == 1
    persisted = Invitation.objects.get()
    assert persisted.pk == original.pk and persisted.expires_at == original.expires_at
    assert persisted.store_slot_released_at is None
    assert EmailLog.objects.count() == 1
