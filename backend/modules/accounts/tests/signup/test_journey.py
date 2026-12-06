# AI contribution: 50% or more AI-generated
"""US-02 (#426) through the API and PostgreSQL: sign up, confirm, sign in."""

from typing import Any

import pytest
from django.test import Client

from modules.accounts.tests.signup.helpers import (
    LOGIN,
    PASSWORD,
    confirmation_key,
    pending_verification,
    sign_up,
    verify,
)

pytestmark = pytest.mark.django_db


def sign_in(email: str) -> Any:
    browser = Client()
    response = browser.post(
        LOGIN, {"email": email, "password": PASSWORD}, content_type="application/json"
    )
    return response, browser


# rule: BR-SIGNUP-001
# rule: BR-SIGNUP-002
def test_sign_up_confirm_and_sign_in_with_any_email_case(
    client: Any,
    queued_mail: list[dict[str, Any]],
    django_capture_on_commit_callbacks: Any,
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        signed_up = sign_up(client, email="New.Applicant@Example.TEST")
    assert pending_verification(signed_up)
    assert pending_verification(sign_in("new.applicant@example.test")[0])

    [job] = queued_mail
    assert verify(Client(), confirmation_key(job)).status_code == 401

    for email in ("new.applicant@example.test", "NEW.APPLICANT@EXAMPLE.TEST"):
        response, browser = sign_in(email)
        assert response.status_code == 200
        me = browser.get("/api/me/").json()
        assert (me["role"], me["language"]) == ("beneficiary", "en")
