# AI contribution: 50% or more AI-generated
"""Preserve the delivery ID while leaving delivery records owned by notifications."""

from typing import Any

from django.db import migrations, models


def clear_missing_delivery_ids(apps: Any, schema_editor: Any) -> None:
    """Drop orphaned IDs before restoring the foreign key on rollback."""
    alias = schema_editor.connection.alias
    invitation = apps.get_model("accounts", "Invitation")
    email_log = apps.get_model("notifications", "EmailLog")
    log_ids = email_log.objects.using(alias).values("pk")
    invitation.objects.using(alias).filter(delivery_log_id__isnull=False).exclude(
        delivery_log_id__in=log_ids
    ).update(delivery_log_id=None)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0010_store_team_restoration")]

    operations = [
        migrations.AlterField(
            model_name="invitation",
            name="delivery_log",
            field=models.UUIDField(blank=True, null=True, db_column="delivery_log_id"),
        ),
        migrations.RenameField(
            model_name="invitation",
            old_name="delivery_log",
            new_name="delivery_log_id",
        ),
        migrations.AlterField(
            model_name="invitation",
            name="delivery_log_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.RunPython(migrations.RunPython.noop, clear_missing_delivery_ids),
    ]
