# AI contribution: 50% or more AI-generated
"""Bind restoration invitations to the original removed staff account."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0009_store_invitation_reservation")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="store_team_removed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="invitation",
            name="restoration_user_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="invitation",
            name="restoration_removed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddConstraint(
            model_name="invitation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    restoration_user_id__isnull=True,
                    restoration_removed_at__isnull=True,
                )
                | models.Q(
                    restoration_user_id__isnull=False,
                    restoration_removed_at__isnull=False,
                    store__isnull=False,
                    household__isnull=True,
                    role="store_staff",
                ),
                name="accounts_invitation_valid_team_restoration",
            ),
        ),
    ]
