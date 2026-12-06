# AI contribution: 50% or more AI-generated
"""US-02 x invitations: an online sign-up nobody confirmed never blocks an invitation.

The invitation link proves the email, so accepting it replaces the unconfirmed
account; a confirmed account still keeps its email.
"""

from typing import Any

import pytest
from allauth.account.models import EmailAddress
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.db.models.query import QuerySet
from django.test import Client

from adapters.mailer.fake import get_fake_mailer
from modules.accounts import queries, services
from modules.accounts.models import User
from modules.accounts.roles import UserRole
from modules.accounts.tests.signup.helpers import (
    EMAIL,
    LOGIN,
    confirmation_key,
    sign_up,
    verify,
)
from modules.notifications.models import EmailLog
from modules.notifications.services import queue_set_password_email
from modules.notifications.tasks import send_email

pytestmark = pytest.mark.django_db
INVITED_PASSWORD = "Invited-secret-5823!"
DIRECT_CONTEXT: Any = None  # sent directly, not by the worker


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_invited_account_replaces_an_unconfirmed_sign_up(
    client: Any, issue_invitation: Any
) -> None:
    sign_up(client)
    token, _ = issue_invitation(email=EMAIL, role=UserRole.INTAKE_WORKER)
    services.accept_invitation(token, INVITED_PASSWORD)
    user = User.objects.get(email=EMAIL)
    assert user.role == UserRole.INTAKE_WORKER
    response = Client().post(
        LOGIN,
        {"email": EMAIL, "password": INVITED_PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.json()["data"]["user"]["id"] == str(user.pk)


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_invitation_email_still_goes_out(
    client: Any,
    issue_invitation: Any,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    """The worker re-checks the invitation before sending (US-18 walk-in path)."""
    sign_up(client)
    token, _ = issue_invitation(email=EMAIL)
    with django_capture_on_commit_callbacks(execute=True):
        log = queue_set_password_email(email=EMAIL, token=token, language="en")
    send_email(DIRECT_CONTEXT, **queued_mail[-1])
    log.refresh_from_db()
    assert log.status == EmailLog.Status.SENT
    [message] = get_fake_mailer().sent
    assert f"/invitation/{token}" in message["text"]


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_confirmed_sign_up_keeps_its_email(
    client: Any,
    issue_invitation: Any,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        sign_up(client)
    verify(client, confirmation_key(queued_mail[-1]))
    with pytest.raises(ValidationError) as error:
        issue_invitation(email=EMAIL)
    assert error.value.code == "email_already_registered"


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_unconfirmed_account_with_records_is_kept(
    client: Any, issue_invitation: Any, monkeypatch: Any
) -> None:
    sign_up(client)
    token, _ = issue_invitation(email=EMAIL)

    def protected(queryset: QuerySet[Any]) -> None:
        raise ProtectedError("referenced", set())

    monkeypatch.setattr(QuerySet, "delete", protected)
    with pytest.raises(ValidationError) as error:
        services.accept_invitation(token, INVITED_PASSWORD)
    assert error.value.code == "email_already_registered"
    assert User.objects.get(email=EMAIL).role == UserRole.BENEFICIARY


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_email_confirmed_during_acceptance_keeps_the_account(
    client: Any, issue_invitation: Any, monkeypatch: Any
) -> None:
    """The owner confirms right after acceptance reads the account: it stays."""
    sign_up(client)
    token, _ = issue_invitation(email=EMAIL)
    read = queries.account_for_email

    def read_then_confirm(email: str, *, lock: bool = False) -> Any:
        account = read(email, lock=lock)
        if lock:
            EmailAddress.objects.filter(email__iexact=email).update(verified=True)
        return account

    monkeypatch.setattr(queries, "account_for_email", read_then_confirm)
    with pytest.raises(ValidationError) as error:
        services.accept_invitation(token, INVITED_PASSWORD)
    assert error.value.code == "email_already_registered"
    assert User.objects.get(email=EMAIL).role == UserRole.BENEFICIARY


# rule: BR-INV-003
# rule: BR-SIGNUP-005
def test_a_verified_extra_address_does_not_confirm_the_sign_in_email(
    client: Any, issue_invitation: Any
) -> None:
    """Issuing, sending and accepting agree: only the sign-in email counts."""
    sign_up(client)
    user = User.objects.get(email=EMAIL)
    EmailAddress.objects.create(user=user, email="extra@example.test", verified=True)
    token, _ = issue_invitation(email=EMAIL, role=UserRole.INTAKE_WORKER)
    assert queries.invitation_is_usable(token, EMAIL)
    services.accept_invitation(token, INVITED_PASSWORD)
    assert User.objects.get(email=EMAIL).role == UserRole.INTAKE_WORKER
