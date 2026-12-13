# AI contribution: 50% or more AI-generated
"""Same-store staff restoration keeps the original account and revokes old sessions."""

from datetime import timedelta
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from modules.accounts import queries, services
from modules.accounts.models import Invitation, User
from modules.accounts.tests.store_team.helpers import (
    INVITE,
    URL,
    make_store,
    make_user,
    member_url,
)
from modules.accounts.tests.store_team.test_workflow import (
    LOGIN,
    PASSWORD,
    delivered_token,
)
from modules.audit.models import AuditEvent

pytestmark = pytest.mark.django_db
RESTORED_PASSWORD = "Synthetic-restore-passphrase-3187!"


def remove_staff(team: Any, staff: User) -> None:
    assert team.client.delete(member_url(staff.pk)).status_code == 204
    staff.refresh_from_db()
    assert not staff.is_active and staff.store_team_removed_at is not None


# rule: BR-TEAM-002
def test_removed_staff_can_accept_own_store_invite_without_reviving_old_session(
    team: Any,
    email_jobs: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    staff = make_user(role="store_staff", store=team.store, password=PASSWORD)
    name = staff.get_full_name()
    old_browser = APIClient()
    assert (
        old_browser.post(
            LOGIN, {"email": staff.email, "password": PASSWORD}, format="json"
        ).status_code
        == 200
    )
    remove_staff(team, staff)
    with django_capture_on_commit_callbacks(execute=True):
        response = team.client.post(
            URL, INVITE | {"email": staff.email.upper()}, format="json"
        )
    assert response.status_code == 201
    invite = Invitation.objects.get(email=staff.email)
    assert invite.restoration_user_id == staff.pk
    assert invite.restoration_removed_at == staff.store_team_removed_at

    [job] = email_jobs
    token = delivered_token(job)
    response = APIClient().post(
        "/api/invitations/accept/",
        {"token": token, "password": RESTORED_PASSWORD},
        format="json",
    )
    assert response.status_code == 200 and response.json() == {"accepted": True}
    assert old_browser.get("/api/me/").status_code == 401
    staff.refresh_from_db()
    assert staff.is_active and staff.store_team_removed_at is None
    assert staff.store_id == team.store.pk and staff.role == "store_staff"
    assert staff.get_full_name() == name
    assert not staff.check_password(PASSWORD) and staff.check_password(
        RESTORED_PASSWORD
    )
    assert User.objects.filter(email=staff.email).count() == 1
    restored = AuditEvent.objects.get(action="reactivate", target_type="user")
    assert restored.target_id == str(staff.pk) and restored.metadata == {}
    browser = APIClient()
    assert (
        browser.post(
            LOGIN, {"email": staff.email, "password": RESTORED_PASSWORD}, format="json"
        ).status_code
        == 200
    )
    assert browser.get("/api/me/").json()["id"] == str(staff.pk)


# rule: BR-TEAM-002
@pytest.mark.parametrize("case", ["another_store", "wrong_role", "unrelated_inactive"])
def test_restoration_is_limited_to_removed_same_store_staff(
    team: Any, case: str
) -> None:
    staff = make_user(
        role="store_staff", store=team.store, is_active=case != "unrelated_inactive"
    )
    payload = INVITE | {"email": staff.email}
    if case != "unrelated_inactive":
        remove_staff(team, staff)
    if case == "another_store":
        team.client.force_authenticate(
            make_user(role="store_manager", store=make_store())
        )
    if case == "wrong_role":
        payload["role"] = "store_manager"

    response = team.client.post(URL, payload, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "email_already_registered"
    assert not Invitation.objects.exists()


# rule: BR-TEAM-002
@pytest.mark.parametrize("change", ["store", "removed_again", "email_unverified"])
def test_restore_token_is_refused_if_the_original_restoration_target_changes(
    team: Any, change: str
) -> None:
    staff = make_user(role="store_staff", store=team.store)
    remove_staff(team, staff)
    token = services.create_store_team_invitation(
        **(INVITE | {"email": staff.email}), store=team.store, invited_by=team.manager
    )
    if change == "store":
        User.objects.filter(pk=staff.pk).update(store=make_store())
    elif change == "removed_again":
        assert staff.store_team_removed_at is not None
        User.objects.filter(pk=staff.pk).update(
            store_team_removed_at=staff.store_team_removed_at + timedelta(seconds=1)
        )
    else:
        EmailAddress.objects.filter(user=staff).update(verified=False)

    assert not queries.invitation_is_usable(token, staff.email)
    with pytest.raises(ValidationError) as failure:
        services.accept_invitation(token, RESTORED_PASSWORD)
    assert failure.value.code == "invitation_invalid"
    staff.refresh_from_db()
    assert not staff.is_active and Invitation.objects.get().accepted_at is None


# rule: BR-TEAM-002
def test_ordinary_invitation_cannot_replace_a_removed_account_if_email_is_unverified(
    team: Any,
) -> None:
    staff = make_user(role="store_staff", store=team.store)
    remove_staff(team, staff)
    EmailAddress.objects.filter(user=staff).update(verified=False)
    with pytest.raises(ValidationError) as failure:
        services.create_invitation(
            email=staff.email,
            first_name=INVITE["first_name"],
            last_name=INVITE["last_name"],
            role=INVITE["role"],
            store=team.store,
        )
    assert failure.value.code == "email_already_registered"
    assert not Invitation.objects.exists()
