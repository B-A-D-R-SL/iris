# AI contribution: 50% or more AI-generated
"""US-02: confirm the email of every account that exists before signup opens.

These accounts were created by staff, invitations or seeds, so their emails are
trusted. Reversing leaves the rows in place: they only matter once allauth
requires confirmed emails, which unapplying US-02 turns off again.
"""

from typing import Any

from django.db import migrations


def confirm_existing_emails(apps: Any, schema_editor: Any) -> None:
    user_model = apps.get_model("accounts", "User")
    email_address = apps.get_model("account", "EmailAddress")
    for user in user_model.objects.exclude(email="").iterator():
        confirm_sign_in_address(email_address, user)


def confirm_sign_in_address(email_address: Any, user: Any) -> None:
    """Verify the row for the sign-in email; other addresses stay as they are.

    Only one row per email may be verified. The sign-in email is this account's,
    so another account that verified it as an extra address keeps that row,
    unverified; that account still signs in with its own email.
    """
    email_address.objects.filter(email__iexact=user.email, verified=True).exclude(
        user_id=user.pk
    ).update(verified=False)
    addresses = email_address.objects.filter(user_id=user.pk)
    if addresses.filter(email__iexact=user.email).update(verified=True):
        return
    email_address.objects.create(
        user_id=user.pk,
        email=user.email.lower(),
        primary=not addresses.filter(primary=True).exists(),
        verified=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0006_invitation_household"),
        ("account", "0009_emailaddress_unique_primary_email"),
    ]

    operations = [
        migrations.RunPython(confirm_existing_emails, migrations.RunPython.noop),
    ]
