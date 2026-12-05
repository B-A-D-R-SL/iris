# AI contribution: 50% or more AI-generated
"""US-02: every account not created by online signup has a confirmed email.

allauth admits an account only when its email has a verified EmailAddress row,
so accounts made by staff, invitations, seeds and tests are trusted on creation.
"""

import importlib
from typing import Any

import pytest
from allauth.account.models import EmailAddress
from django.apps import apps as django_apps

from modules.accounts import services, signals
from modules.accounts.models import User
from modules.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
LOGIN = "/api/auth/browser/v1/auth/login"
PASSWORD = "Uncommon-secret-9146!"


def test_factory_account_has_a_verified_primary_email() -> None:
    user: Any = UserFactory(email="Staff.Person@Example.TEST")
    address = EmailAddress.objects.get(user=user)
    assert (address.email, address.verified, address.primary) == (
        "staff.person@example.test",
        True,
        True,
    )


def test_create_user_account_can_sign_in(client: Any) -> None:
    User.objects.create_user("made-by-staff@example.test", PASSWORD)
    response = client.post(
        LOGIN,
        {"email": "made-by-staff@example.test", "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200


def test_invited_account_has_a_verified_email(issue_invitation: Any) -> None:
    token, invitation = issue_invitation()
    services.accept_invitation(token, PASSWORD)
    assert EmailAddress.objects.filter(
        email=invitation.email.lower(), verified=True
    ).exists()


def test_account_awaiting_confirmation_gets_no_address() -> None:
    user = User(email="online@example.test")
    user.awaits_email_confirmation = True
    user.save()
    assert not EmailAddress.objects.filter(user=user).exists()


def test_raw_fixture_load_is_left_alone() -> None:
    user: Any = UserFactory()
    EmailAddress.objects.filter(user=user).delete()
    signals.confirm_email_of_account_made_by_staff(
        User, instance=user, created=True, raw=True
    )
    assert not EmailAddress.objects.filter(user=user).exists()


def confirm_existing_emails() -> None:
    migration = importlib.import_module(
        "modules.accounts.migrations.0007_confirm_existing_emails"
    )
    migration.confirm_existing_emails(django_apps, None)


def test_migration_confirms_every_existing_account_once() -> None:
    without: Any = UserFactory()
    EmailAddress.objects.filter(user=without).delete()
    already: Any = UserFactory()
    confirm_existing_emails()
    address = EmailAddress.objects.get(user=without)
    assert (address.verified, address.primary) == (True, True)
    assert EmailAddress.objects.filter(user=already).count() == 1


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
