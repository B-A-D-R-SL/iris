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
    with_address = email_address.objects.values("user_id")
    email_address.objects.bulk_create(
        email_address(
            user_id=user.pk, email=user.email.lower(), primary=True, verified=True
        )
        for user in user_model.objects.exclude(pk__in=with_address).exclude(email="")
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0006_invitation_household"),
        ("account", "0009_emailaddress_unique_primary_email"),
    ]

    operations = [
        migrations.RunPython(confirm_existing_emails, migrations.RunPython.noop),
    ]
