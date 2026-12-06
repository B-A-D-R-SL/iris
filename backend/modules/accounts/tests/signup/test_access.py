# AI contribution: 50% or more AI-generated
"""US-02 (#426): who may sign up, and what an email already in use reveals."""

from typing import Any

import pytest
from django.conf import settings
from django.contrib.auth.hashers import get_hasher
from django.core.cache import cache
from django.test import Client

from modules.accounts.models import User
from modules.accounts.tests.factories import UserFactory
from modules.accounts.tests.signup.helpers import (
    EMAIL,
    PASSWORD,
    pending_verification,
    sign_up,
)
from modules.notifications.models import EmailLog
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db
ROLES = ["beneficiary", "store_staff", "store_manager", "intake_worker", "admin"]


def test_anonymous_visitor_may_sign_up(client: Any) -> None:
    assert pending_verification(sign_up(client))
    assert User.objects.filter(email=EMAIL).exists()


@pytest.mark.parametrize("role", ROLES)
def test_signed_in_roles_are_refused(client: Any, role: str) -> None:
    store = StoreFactory() if role.startswith("store_") else None
    client.force_login(UserFactory(role=role, store=store))
    assert sign_up(client).status_code == 409
    assert not User.objects.filter(email=EMAIL).exists()


def test_signup_requires_csrf() -> None:
    assert sign_up(Client(enforce_csrf_checks=True)).status_code == 403
    assert not User.objects.filter(email=EMAIL).exists()


# rule: BR-SIGNUP-003
@pytest.mark.parametrize("state", ["active", "inactive", "unconfirmed"])
def test_existing_email_gets_the_same_answer_and_tells_only_its_owner(
    client: Any,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
    state: str,
) -> None:
    if state == "unconfirmed":
        sign_up(Client())
        queued_mail.clear()
        cache.clear()  # past allauth's 3-minute cooldown for that address
    else:
        UserFactory(email=EMAIL, is_active=state == "active")
    with django_capture_on_commit_callbacks(execute=True):
        response = sign_up(client, email="New-Applicant@Example.test")
    assert pending_verification(response)
    assert User.objects.filter(email__iexact=EMAIL).count() == 1
    # The email goes to the address's owner, not to whoever filled in the form.
    [job] = queued_mail
    log = EmailLog.objects.get(pk=job["email_log_id"])
    assert (log.template_key, log.to_email) == ("account_exists", EMAIL)
    assert job["context"] == {
        "reset_url": f"{settings.PUBLIC_APP_ORIGIN}/forgot-password"
    }


# rule: BR-LANG-003
@pytest.mark.parametrize(("saved", "browser"), [("en", "fr"), ("fr", "en")])
def test_existing_email_owner_is_told_in_their_saved_language(
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
    saved: str,
    browser: str,
) -> None:
    """Whoever fills in the form, in whatever language, does not choose it."""
    UserFactory(email=EMAIL, preferred_language=saved)
    visitor = Client(headers={"accept-language": browser})
    with django_capture_on_commit_callbacks(execute=True):
        response = sign_up(visitor, email=EMAIL.upper(), preferred_language=browser)
    assert pending_verification(response)
    [job] = queued_mail
    log = EmailLog.objects.get(pk=job["email_log_id"])
    assert (log.template_key, log.language) == ("account_exists", saved)


def count_hashes(monkeypatch: Any) -> list[str]:
    """Every password the configured hasher encodes from now on."""
    hasher = type(get_hasher())
    encode = hasher.encode
    passwords: list[str] = []

    def counting_encode(self: Any, password: str, *args: Any, **kwargs: Any) -> str:
        passwords.append(password)
        return encode(self, password, *args, **kwargs)

    monkeypatch.setattr(hasher, "encode", counting_encode)
    return passwords


# rule: BR-SIGNUP-003
@pytest.mark.parametrize("existing", [False, True])
def test_new_and_existing_email_both_hash_the_password_once(
    client: Any, monkeypatch: Any, existing: bool
) -> None:
    """Hashing dominates the response time, so both answers take as long."""
    if existing:
        UserFactory(email=EMAIL)
    hashed = count_hashes(monkeypatch)
    assert pending_verification(sign_up(client))
    assert hashed == [PASSWORD]


# rule: BR-SIGNUP-003
@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    "invalid", [{"accept_terms": False}, {"preferred_language": "de"}]
)
def test_rejected_sign_up_hashes_nothing_for_new_or_existing_email(
    client: Any, monkeypatch: Any, existing: bool, invalid: dict[str, Any]
) -> None:
    """A refused form saves nothing, so neither email may pay for a hash."""
    if existing:
        UserFactory(email=EMAIL)
    hashed = count_hashes(monkeypatch)
    assert sign_up(client, **invalid).status_code == 400
    assert hashed == []
