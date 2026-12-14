# AI contribution: 50% or more AI-generated
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("reservations", "0002_reservation_timestamps_and_indexes"),
    ]

    operations = [
        migrations.AddField(
            model_name="reservation",
            name="pickup_reminder_queued_at",
            field=models.DateTimeField(blank=True, default=None, null=True),
        ),
    ]
