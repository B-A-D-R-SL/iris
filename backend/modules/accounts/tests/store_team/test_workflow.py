# AI contribution: 50% or more AI-generated
"""US-06/#767: invitation delivery, acceptance and removal through real sessions."""

import re
from hashlib import sha256
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from rest_framework.test import APIClient

from adapters.mailer.fake import get_fake_mailer
from modules.accounts.models import Invitation, User
from modules.accounts.tests.store_team.helpers import INVITE, URL, make_user, member_url
from modules.audit.models import AuditEvent
from modules.notifications.models import EmailLog
from modules.notifications.tasks import send_email

pytestmark = pytest.mark.django_db
PASSWORD = "Generated-team-secret-5381!"
LOGIN = "/api/auth/browser/v1/auth/login"
# Direct delivery tests intentionally omit the worker-injected JobContext.
DIRECT_CONTEXT: Any = None


def delivered_token(job: dict[str, Any]) -> str:
    """Read the invitation from the real template delivered through the fake adapter."""
    send_email(DIRECT_CONTEXT, **job)
    [message] = get_fake_mailer().sent
    match = re.search(r"/invitation/([A-Za-z0-9_-]{43})", message["text"])
    assert match is not None
    return match.group(1)


def assert_membership(team: Any, user: Any, role: str) -> None:
    assert user.role == role and user.store_id == team.store.pk and user.is_active
    assert user.check_password(PASSWORD)
    assert EmailAddress.objects.get(user=user, email=user.email).verified
    member = next(
        row
        for row in team.client.get(URL).json()["members"]
        if row["id"] == str(user.pk)
    )
    assert member["role"] == role and member["can_remove"] == (role == "store_staff")


# rule: BR-TEAM-001
# rule: BR-TEAM-004
@pytest.mark.parametrize(
    "role,language", [("store_staff", "fr"), ("store_manager", "en")]
)
def test_invite_email_and_acceptance_create_the_assigned_store_account(
    team: Any,
    email_jobs: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
    role: str,
    language: str,
) -> None:
    team.manager.preferred_language = language
    team.manager.save(update_fields=["preferred_language"])
    with django_capture_on_commit_callbacks(execute=True):
        response = team.client.post(URL, INVITE | {"role": role}, format="json")
        assert response.status_code == 201
        assert response.json() == {"created": True, "delivery": "pending"}
        assert email_jobs == [] and get_fake_mailer().sent == []
    [job] = email_jobs
    log = EmailLog.objects.get()
    assert log.template_key == "invitation" and log.language == language
    assert log.to_email == INVITE["email"] and log.user_id is None
    token = delivered_token(job)
    invitation = Invitation.objects.get()
    event = AuditEvent.objects.get(action="invite", target_type="invitation")
    assert event.actor_id == team.manager.pk and event.target_id == str(invitation.pk)
    assert event.metadata == {"role": role}
    assert invitation.token_hash == sha256(token.encode()).hexdigest()
    assert token not in str(response.json())
    assert token not in str(EmailLog.objects.values().get())
    accepted = APIClient().post(
        "/api/invitations/accept/",
        {"token": token, "password": PASSWORD},
        format="json",
    )
    assert accepted.status_code == 200 and accepted.json() == {"accepted": True}
    user = User.objects.get(email=INVITE["email"])
    assert_membership(team, user, role)
    invitation.refresh_from_db()
    assert invitation.accepted_at is not None
    log.refresh_from_db()
    assert log.status == EmailLog.Status.SENT


# rule: BR-TEAM-002
def test_removal_revokes_an_existing_session_and_refuses_a_new_sign_in(
    team: Any,
) -> None:
    staff = make_user(role="store_staff", store=team.store, password=PASSWORD)
    browser = APIClient()
    signed_in = browser.post(
        LOGIN, {"email": staff.email, "password": PASSWORD}, format="json"
    )
    assert signed_in.status_code == 200
    assert browser.get("/api/me/").json()["id"] == str(staff.pk)
    assert team.client.delete(member_url(staff.pk)).status_code == 204
    assert browser.get("/api/me/").status_code == 401
    assert (
        browser.post(
            "/api/store/pickups/lookup/", {"code": "ABC123"}, format="json"
        ).status_code
        == 401
    )
    refused = APIClient().post(
        LOGIN, {"email": staff.email, "password": PASSWORD}, format="json"
    )
    assert refused.status_code == 401
    staff.refresh_from_db()
    assert not staff.is_active and staff.store_id == team.store.pk


# rule: BR-NOTIF-002
def test_queue_failure_keeps_the_invitation_and_reports_failed_delivery(
    team: Any,
    email_jobs: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: Any,
) -> None:
    failed_jobs: list[dict[str, Any]] = []

    def unavailable(**kwargs: Any) -> None:
        failed_jobs.append(kwargs)
        raise ConnectionError("generated queue failure")

    with monkeypatch.context() as failure:
        failure.setattr(send_email, "defer", unavailable)
        with django_capture_on_commit_callbacks(execute=True):
            response = team.client.post(URL, INVITE, format="json")
    assert response.status_code == 201
    assert response.json() == {"created": True, "delivery": "pending"}
    original = Invitation.objects.get(email=INVITE["email"])
    log = EmailLog.objects.get()
    assert original.delivery_log_id == log.pk
    assert log.status == EmailLog.Status.FAILED and log.error == "queue_unavailable"
    assert log.attempts == 0 and email_jobs == [] and get_fake_mailer().sent == []
    assert AuditEvent.objects.get(action="invite").actor_id == team.manager.pk
    [pending] = team.client.get(URL).json()["pending_invitations"]
    assert pending["delivery"] == "failed"

    with django_capture_on_commit_callbacks(execute=True):
        retry = team.client.post(URL, INVITE, format="json")
    assert retry.status_code == 201
    original.refresh_from_db()
    assert original.store_slot_released_at is not None
    fresh = Invitation.objects.exclude(pk=original.pk).get()
    [job] = email_jobs
    assert job["email_log_id"] == str(fresh.delivery_log_id)
    old_token = failed_jobs[0]["context"]["invitation_url"].rsplit("/", 1)[-1]
    expired = APIClient().post(
        "/api/invitations/accept/",
        {"token": old_token, "password": PASSWORD},
        format="json",
    )
    assert expired.status_code == 400 and expired.json()["code"] == "invitation_expired"
    assert delivered_token(job) != old_token
    duplicate = team.client.post(URL, INVITE, format="json")
    assert (
        duplicate.status_code == 409
        and duplicate.json()["code"] == "invitation_pending"
    )


def test_removal_logs_once_after_commit_without_personal_data(
    team: Any,
    invitation_logs: pytest.LogCaptureFixture,
    django_capture_on_commit_callbacks: Any,
) -> None:
    staff = make_user(role="store_staff", store=team.store)
    with django_capture_on_commit_callbacks(execute=True):
        assert team.client.delete(member_url(staff.pk)).status_code == 204
        assert not any(r.name == "iris.accounts" for r in invitation_logs.records)
    with django_capture_on_commit_callbacks(execute=True):
        assert team.client.delete(member_url(staff.pk)).status_code == 204
        assert team.client.delete(member_url(team.manager.pk)).status_code == 403
    [record] = [r for r in invitation_logs.records if r.name == "iris.accounts"]
    assert record.__dict__["event"] == "store_team_member_removed"
    assert staff.email not in str(record.__dict__)


# rule: BR-SIGNUP-005
def test_invitation_can_replace_an_unconfirmed_online_account(team: Any) -> None:
    existing = make_user(email=INVITE["email"])
    EmailAddress.objects.filter(user=existing).update(verified=False)
    response = team.client.post(URL, INVITE, format="json")
    assert response.status_code == 201
    assert Invitation.objects.get().email == existing.email
    existing.refresh_from_db()
    assert existing.role == "beneficiary" and existing.is_active


# rule: BR-TEAM-001
def test_deactivated_store_can_still_manage_its_team(team: Any) -> None:
    team.store.is_active = False
    team.store.save(update_fields=["is_active"])
    staff = make_user(role="store_staff", store=team.store)
    assert team.client.get(URL).status_code == 200
    assert team.client.post(URL, INVITE, format="json").status_code == 201
    assert Invitation.objects.get().store_id == team.store.pk
    assert team.client.delete(member_url(staff.pk)).status_code == 204
    staff.refresh_from_db()
    assert not staff.is_active
