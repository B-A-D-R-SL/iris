# AI contribution: 50% or more AI-generated

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="emaillog",
            name="bounced_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="emaillog",
            name="provider_message_id",
            field=models.UUIDField(blank=True, null=True, unique=True),
        ),
        migrations.AddConstraint(
            model_name="emaillog",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("bounced_at__isnull", True),
                    models.Q(
                        ("status", "sent"), ("provider_message_id__isnull", False)
                    ),
                    _connector="OR",
                ),
                name="notifications_email_bounce_correlation",
            ),
        ),
    ]
