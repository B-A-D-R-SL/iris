# AI contribution: 50% or more AI-generated
"""US-02 x US-93: an account whose email nobody confirmed cannot hold a walk-in file.

Online signup creates the account before its email is confirmed, so anyone
could start one with a walk-in client's email.
"""

from typing import Any

import pytest
from allauth.account.models import EmailAddress
from rest_framework.test import APIClient

from modules.accounts import queries as account_queries
from modules.households.account_link_queries import AccountLink, account_link
from modules.households.models import Household
from modules.households.tests.linking.helpers import (
    HOLDER_EMAIL,
    account,
    approved_walk_in,
)

pytestmark = pytest.mark.django_db
MESSAGES = {
    "en": (
        "This account's email address is not confirmed. Ask the person to confirm "
        "it, then link it. If they did not create the account, they must also "
        "reset the password."
    ),
    "fr": (
        "L'adresse courriel de ce compte n'est pas confirmée. Demandez à la personne "
        "de la confirmer, puis liez-le. Si elle n'a pas créé ce compte, elle doit "
        "aussi réinitialiser le mot de passe."
    ),
}


def unconfirmed() -> Any:
    user = account()
    EmailAddress.objects.filter(user=user).update(verified=False)
    return user


def test_account_summary_reports_confirmation() -> None:
    unconfirmed()
    summary = account_queries.account_for_email(HOLDER_EMAIL.upper())
    assert summary is not None
    assert summary.email_confirmed is False


def test_account_summary_of_a_confirmed_account() -> None:
    account()
    summary = account_queries.account_for_email(HOLDER_EMAIL)
    assert summary is not None
    assert summary.email_confirmed is True


# rule: BR-HH-ACCOUNT-002
def test_unconfirmed_account_cannot_be_linked(staff: Any) -> None:
    household = approved_walk_in(staff)
    unconfirmed()
    assert account_link(household) == AccountLink(
        "cannot_link", "email_unconfirmed", None, None
    )


# rule: BR-HH-ACCOUNT-002
def test_confirmed_account_still_links(staff: Any) -> None:
    household = approved_walk_in(staff)
    account()
    assert account_link(household).status == "can_link"


# rule: BR-HH-ACCOUNT-002
@pytest.mark.parametrize("language", ["en", "fr"])
def test_link_endpoint_refuses_it_and_saves_nothing(staff: Any, language: str) -> None:
    household = approved_walk_in(staff)
    unconfirmed()
    client = APIClient(HTTP_ACCEPT_LANGUAGE=language)
    client.force_login(staff)
    response = client.post(
        f"/api/staff/households/{household.pk}/link-account/",
        {"identity_confirmed": True},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["fields"] == {"non_field_errors": [MESSAGES[language]]}
    assert Household.objects.get(pk=household.pk).holder_id is None
