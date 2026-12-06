# AI contribution: 50% or more AI-generated
"""US-02: only accounts made through a trusted path start with a confirmed email.

allauth admits an account only when its email has a verified EmailAddress row.
create_user (invitations, superusers, factories), the seed and the dev admin
vouch for the email; any other new account must confirm it.
"""

import importlib
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from django.apps import apps as django_apps

from modules.accounts import services
from modules.accounts.models import User
from modules.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
LOGIN = "/api/auth/browser/v1/auth/login"
PASSWORD = "Uncommon-secret-9146!"


# rule: BR-SIGNUP-004
def test_factory_account_has_a_verified_primary_email() -> None:
    user: Any = UserFactory(email="Staff.Person@Example.TEST")
    address = EmailAddress.objects.get(user=user)
    assert (address.email, address.verified, address.primary) == (
        "staff.person@example.test",
        True,
        True,
    )


# rule: BR-SIGNUP-004
def test_create_user_account_can_sign_in(client: Any) -> None:
    User.objects.create_user("made-by-staff@example.test", PASSWORD)
    response = client.post(
        LOGIN,
        {"email": "made-by-staff@example.test", "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200


# rule: BR-SIGNUP-004
def test_invited_account_has_a_verified_email(issue_invitation: Any) -> None:
    token, invitation = issue_invitation()
    services.accept_invitation(token, PASSWORD)
    assert EmailAddress.objects.filter(
        email=invitation.email.lower(), verified=True
    ).exists()


# rule: BR-SIGNUP-004
def test_invited_email_another_account_verified_goes_to_the_invited_account(
    issue_invitation: Any,
) -> None:
    """The link proves the email: the other account keeps its own sign-in address."""
    other: Any = UserFactory(email="other@example.test")
    EmailAddress.objects.create(user=other, email="invited@example.test", verified=True)
    token, _ = issue_invitation(email="invited@example.test")
    services.accept_invitation(token, PASSWORD)
    invited = User.objects.get(email="invited@example.test")
    assert EmailAddress.objects.get(user=invited).verified
    assert set(
        EmailAddress.objects.filter(user=other).values_list("email", "verified")
    ) == {("other@example.test", True), ("invited@example.test", False)}


# rule: BR-SIGNUP-004
def test_account_saved_without_a_trusted_path_has_no_verified_address() -> None:
    user = User.objects.create(email="saved-directly@example.test")
    assert not EmailAddress.objects.filter(user=user, verified=True).exists()


# rule: BR-SIGNUP-004
def test_trusting_an_email_again_keeps_one_verified_address() -> None:
    user: Any = UserFactory(email="Seeded@Example.TEST")
    User.objects.trust_email(user)
    address = EmailAddress.objects.get(user=user)
    assert (address.email, address.verified, address.primary) == (
        "seeded@example.test",
        True,
        True,
    )


# rule: BR-SIGNUP-004
def test_failed_trust_saves_no_account(monkeypatch: Any) -> None:
    """A retry must not meet a half-made account that holds the email."""

    def unavailable(manager: Any, user: Any) -> None:
        raise RuntimeError("address table unavailable")

    monkeypatch.setattr(type(User.objects), "trust_email", unavailable)
    with pytest.raises(RuntimeError):
        User.objects.create_superuser("first-admin@example.test", PASSWORD)
    assert not User.objects.filter(email="first-admin@example.test").exists()


def confirm_existing_emails() -> None:
    migration = importlib.import_module(
        "modules.accounts.migrations.0007_confirm_existing_emails"
    )
    migration.confirm_existing_emails(django_apps, None)


# rule: BR-SIGNUP-004
def test_migration_confirms_every_existing_account_once() -> None:
    without: Any = UserFactory()
    EmailAddress.objects.filter(user=without).delete()
    already: Any = UserFactory()
    confirm_existing_emails()
    address = EmailAddress.objects.get(user=without)
    assert (address.verified, address.primary) == (True, True)
    assert EmailAddress.objects.filter(user=already).count() == 1


# rule: BR-SIGNUP-004
def test_migration_confirms_an_unverified_sign_in_address(client: Any) -> None:
    User.objects.create_user("Added.Later@example.test", PASSWORD)
    EmailAddress.objects.update(verified=False)
    confirm_existing_emails()
    response = client.post(
        LOGIN,
        {"email": "added.later@example.test", "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert EmailAddress.objects.count() == 1


# rule: BR-SIGNUP-004
def test_migration_adds_the_sign_in_address_beside_another_one() -> None:
    user: Any = UserFactory(email="main@example.test")
    EmailAddress.objects.filter(user=user).update(
        email="other@example.test", verified=False
    )
    confirm_existing_emails()
    assert set(
        EmailAddress.objects.filter(user=user).values_list(
            "email", "verified", "primary"
        )
    ) == {("other@example.test", False, True), ("main@example.test", True, False)}


# rule: BR-SIGNUP-004
@pytest.mark.parametrize("sign_in_row", ["missing", "unverified"])
def test_migration_gives_a_sign_in_address_back_to_its_account(
    sign_in_row: str,
) -> None:
    """Another account verified it as an extra address: that copy is unverified."""
    owner: Any = UserFactory(email="shared@example.test")
    if sign_in_row == "missing":
        EmailAddress.objects.filter(user=owner).delete()
    else:
        EmailAddress.objects.filter(user=owner).update(verified=False)
    other: Any = UserFactory(email="other@example.test")
    EmailAddress.objects.create(user=other, email="shared@example.test", verified=True)
    confirm_existing_emails()
    assert EmailAddress.objects.get(user=owner, email="shared@example.test").verified
    assert set(
        EmailAddress.objects.filter(user=other).values_list("email", "verified")
    ) == {("other@example.test", True), ("shared@example.test", False)}
