# AI contribution: 50% or more AI-generated
"""Reserve one unaccepted store invitation per normalized email."""

from typing import Any

import django.db.models.deletion
from django.db import migrations, models
from django.db.models.functions import Lower
from django.utils import timezone


def release_expired_store_slots(apps: Any, schema_editor: Any) -> None:
    invitation = apps.get_model("accounts", "Invitation")
    now = timezone.now()
    unused = invitation.objects.using(schema_editor.connection.alias).filter(
        store__isnull=False, accepted_at__isnull=True
    )
    duplicates = (
        unused.filter(expires_at__gt=now)
        .annotate(email_key=Lower("email"))
        .values("store_id", "email_key")
        .annotate(total=models.Count("pk"))
        .filter(total__gt=1)
    )
    if duplicates.exists():
        raise RuntimeError(
            "Resolve duplicate live store invitations before adding the reservation constraint."
        )
    unused.filter(expires_at__lte=now).update(store_slot_released_at=now)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_user_terms_accepted_at"),
        ("notifications", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="invitation",
            name="store_slot_released_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="invitation",
            name="delivery_log",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="notifications.emaillog",
            ),
        ),
        migrations.RunPython(release_expired_store_slots, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="invitation",
            constraint=models.CheckConstraint(
                condition=models.Q(store_slot_released_at__isnull=True)
                | models.Q(expires_at__lte=models.F("store_slot_released_at")),
                name="accounts_invitation_release_after_expiry",
            ),
        ),
        migrations.AddConstraint(
            model_name="invitation",
            constraint=models.UniqueConstraint(
                models.F("store"),
                Lower("email"),
                condition=models.Q(
                    store__isnull=False,
                    accepted_at__isnull=True,
                    store_slot_released_at__isnull=True,
                ),
                name="accounts_invitation_pending_store_email",
                violation_error_code="invitation_pending",
                violation_error_message=(
                    "An invitation for this email address is already pending for this store."
                ),
            ),
        ),
    ]
