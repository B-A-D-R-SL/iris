# AI contribution: 50% or more AI-generated
"""US-02 (#426) criterion 2: the email is confirmed by a link valid 24 hours."""

import logging
import time
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from django.test import Client

from adapters.mailer.fake import get_fake_mailer
from modules.accounts.models import User
from modules.accounts.tests.factories import UserFactory
from modules.accounts.tests.signup.helpers import (
    EMAIL,
    LOGIN,
    PASSWORD,
    confirmation_key,
    error_code,
    pending_verification,
    sign_up,
    verify,
)
from modules.notifications.models import EmailLog
from modules.notifications.tasks import send_email
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db
ROLES = ["beneficiary", "store_staff", "store_manager", "intake_worker", "admin"]
DAY = 24 * 60 * 60
# The worker task runs directly, without a Procrastinate job context.
DIRECT_CONTEXT: Any = None


@pytest.fixture
def clock(monkeypatch: Any) -> list[float]:
    """allauth signs keys and counts rate limits with time.time()."""
    now = [1_800_000_000.0]
    monkeypatch.setattr(time, "time", lambda: now[0])
    return now


@pytest.fixture
def key(
    client: Any,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> str:
    """Sign up in `client` and return the key from the queued email's link."""
    with django_capture_on_commit_callbacks(execute=True):
        assert pending_verification(sign_up(client))
    [job] = queued_mail
    return confirmation_key(job)


def confirmed() -> bool:
    return bool(EmailAddress.objects.get(email=EMAIL).verified)


# rule: BR-SIGNUP-002
def test_confirmation_email_uses_the_chosen_language_and_the_frontend_link(
    key: str, queued_mail: list[dict[str, Any]]
) -> None:
    [job] = queued_mail
    log = EmailLog.objects.get(pk=job["email_log_id"])
    assert (log.template_key, log.language) == ("account_confirmation", "en")
    send_email(DIRECT_CONTEXT, **job)
    [message] = get_fake_mailer().sent
    assert job["context"]["confirmation_url"] in message["text"]
    assert "valid for 24 hours" in message["text"]


# rule: BR-SIGNUP-002
def test_unconfirmed_account_cannot_sign_in(
    key: str, queued_mail: list[dict[str, Any]]
) -> None:
    response = Client().post(
        LOGIN, {"email": EMAIL, "password": PASSWORD}, content_type="application/json"
    )
    assert pending_verification(response)
    assert not confirmed()


# rule: BR-SIGNUP-002
def test_signing_in_after_three_minutes_sends_a_new_link(
    clock: list[float],
    key: str,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    clock[0] += 181
    with django_capture_on_commit_callbacks(execute=True):
        response = Client().post(
            LOGIN,
            {"email": EMAIL, "password": PASSWORD},
            content_type="application/json",
        )
    assert pending_verification(response)
    assert len(queued_mail) == 2
    assert confirmation_key(queued_mail[-1])


# rule: BR-SIGNUP-002
@pytest.mark.parametrize(("age", "status"), [(DAY, 401), (DAY + 1, 400)])
def test_link_is_valid_for_24_hours(
    clock: list[float], key: str, age: int, status: int
) -> None:
    clock[0] += age
    response = verify(Client(), key)
    assert response.status_code == status
    assert confirmed() is (status == 401)


# rule: BR-SIGNUP-002
def test_expired_link_is_reported_as_invalid_or_expired(
    clock: list[float], key: str
) -> None:
    clock[0] += DAY + 1
    assert error_code(verify(Client(), key)) == "invalid_or_expired_key"


# rule: BR-SIGNUP-002
def test_confirming_in_the_browser_that_signed_up_signs_in(
    client: Any, key: str
) -> None:
    response = verify(client, key)
    assert response.status_code == 200
    assert response.json()["meta"]["is_authenticated"] is True
    assert client.session["_auth_user_id"] == str(User.objects.get(email=EMAIL).pk)


# rule: BR-SIGNUP-002
def test_confirming_in_another_browser_confirms_without_signing_in(key: str) -> None:
    other = Client()
    response = verify(other, key)
    assert response.status_code == 401
    assert response.json()["meta"]["is_authenticated"] is False
    assert confirmed()
    assert "_auth_user_id" not in other.session


# rule: BR-SIGNUP-002
def test_link_used_twice_is_refused(key: str) -> None:
    assert verify(Client(), key).status_code == 401
    second = verify(Client(), key)
    assert second.status_code == 400
    assert error_code(second) == "invalid_or_expired_key"


# rule: BR-SIGNUP-002
def test_malformed_key_is_refused() -> None:
    response = verify(Client(), "not-a-key")
    assert response.status_code == 400
    assert error_code(response) == "invalid_or_expired_key"


# rule: BR-SIGNUP-002
@pytest.mark.parametrize("role", ROLES)
def test_any_signed_in_role_may_use_a_key_and_only_that_account_is_confirmed(
    key: str, role: str
) -> None:
    store = StoreFactory() if role.startswith("store_") else None
    caller: Any = UserFactory(role=role, store=store)
    browser = Client()
    browser.force_login(caller)
    assert verify(browser, key).status_code == 200
    assert confirmed()
    assert browser.session["_auth_user_id"] == str(caller.pk)


def test_confirmation_logs_only_the_user_id(
    key: str, caplog: Any, django_capture_on_commit_callbacks: Any
) -> None:
    with (
        caplog.at_level(logging.INFO, logger="iris.auth"),
        django_capture_on_commit_callbacks(execute=True),
    ):
        verify(Client(), key)
    [record] = [
        r for r in caplog.records if getattr(r, "event", "") == "email_confirmed"
    ]
    assert record.user_id == User.objects.get(email=EMAIL).pk
    for logged in caplog.records:
        text = f"{logged.getMessage()} {vars(logged)}"
        assert EMAIL not in text
        assert key not in text


# rule: BR-SIGNUP-002
def test_unconfirmed_account_can_request_a_password_reset(
    key: str,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    """Whoever owns the inbox can take over an account someone else started."""
    with django_capture_on_commit_callbacks(execute=True):
        response = Client().post(
            "/api/auth/browser/v1/auth/password/request",
            {"email": EMAIL},
            content_type="application/json",
        )
    assert response.status_code == 200
    log = EmailLog.objects.get(pk=queued_mail[-1]["email_log_id"])
    assert log.template_key == "password_reset"
