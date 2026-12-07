# AI contribution: 50% or more AI-generated
"""US-02 (#426) criteria 1 and 3: the signup fields and the account they create."""

import logging
import uuid
from typing import Any

import pytest
from allauth.account.models import EmailAddress

from modules.accounts.models import User
from modules.accounts.tests.signup.helpers import (
    EMAIL,
    PASSWORD,
    field_errors,
    pending_verification,
    sign_up,
)
from modules.households.account_link_queries import holds_household
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db


def new_account() -> Any:
    return User.objects.get(email=EMAIL)


# rule: BR-SIGNUP-001
def test_signup_creates_a_beneficiary_with_no_household(client: Any) -> None:
    assert pending_verification(sign_up(client))
    user = new_account()
    assert (user.role, user.store_id, user.preferred_language) == (
        "beneficiary",
        None,
        "en",
    )
    assert user.terms_accepted_at is not None
    assert user.check_password(PASSWORD)
    assert user.is_active
    assert not user.is_staff
    assert not holds_household(user.pk)
    assert EmailAddress.objects.get(user=user).verified is False


# rule: BR-SIGNUP-001
def test_language_defaults_to_french(client: Any) -> None:
    assert pending_verification(sign_up(client, preferred_language=None))
    assert new_account().preferred_language == "fr"


# rule: BR-SIGNUP-001
@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short-9!", "password_too_short"),
        ("password1234", "password_too_common"),
        ("new-applicant-example", "password_too_similar"),
        ("8402751936", "password_entirely_numeric"),
    ],
)
def test_password_rules(client: Any, password: str, code: str) -> None:
    response = sign_up(client, password=password)
    assert response.status_code == 400
    assert ("password", code) in field_errors(response)
    assert not User.objects.filter(email=EMAIL).exists()


# rule: BR-SIGNUP-001
def test_spaces_around_the_password_are_dropped_as_at_sign_in(client: Any) -> None:
    """allauth's signup and login inputs both strip the password (Django CharField)."""
    assert pending_verification(sign_up(client, password=f"  {PASSWORD}  "))
    user = new_account()
    assert user.check_password(PASSWORD)
    assert not user.check_password(f"  {PASSWORD}  ")


# rule: BR-SIGNUP-001
@pytest.mark.parametrize("accept", [False, None])
def test_terms_must_be_accepted(client: Any, accept: bool | None) -> None:
    response = sign_up(client, accept_terms=accept)
    assert response.status_code == 400
    assert field_errors(response) == [("accept_terms", "terms_required")]
    assert not User.objects.filter(email=EMAIL).exists()


# rule: BR-SIGNUP-001
def test_terms_message_follows_the_request_language(client: Any) -> None:
    response = client.post(
        "/api/auth/browser/v1/auth/signup",
        {"email": EMAIL, "password": PASSWORD},
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE="fr",
    )
    [error] = response.json()["errors"]
    assert error["message"] == (
        "Acceptez les conditions d'utilisation et la politique de confidentialité."
    )


# rule: BR-SIGNUP-001
@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("email", "not-an-email", "invalid"),
        ("preferred_language", "de", "invalid_choice"),
    ],
)
def test_invalid_email_and_language_are_refused(
    client: Any, field: str, value: str, code: str
) -> None:
    response = sign_up(client, **{field: value})
    assert response.status_code == 400
    assert field_errors(response) == [(field, code)]
    assert not User.objects.filter(email=EMAIL).exists()


# rule: BR-SIGNUP-001
def test_role_store_and_household_in_the_body_are_ignored(client: Any) -> None:
    store: Any = StoreFactory()
    response = sign_up(
        client,
        role="admin",
        store=str(store.pk),
        household=str(uuid.uuid4()),
        is_staff=True,
    )
    assert pending_verification(response)
    user = new_account()
    assert (user.role, user.store_id, user.is_staff) == ("beneficiary", None, False)


def test_signup_logs_only_the_user_id(
    client: Any, caplog: Any, django_capture_on_commit_callbacks: Any
) -> None:
    with (
        caplog.at_level(logging.INFO, logger="iris.auth"),
        django_capture_on_commit_callbacks(execute=True),
    ):
        sign_up(client)
    [record] = [
        r for r in caplog.records if getattr(r, "event", "") == "signup_completed"
    ]
    assert record.user_id == new_account().pk
    for logged in caplog.records:
        text = f"{logged.getMessage()} {vars(logged)}"
        assert EMAIL not in text
        assert PASSWORD not in text
