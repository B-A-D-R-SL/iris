# AI contribution: 50% or more AI-generated
import uuid

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models
from django.db.models import Min


def preserve_recorded_reminders(apps, schema_editor):
    """Existing timestamped reservations must not be reissued after this upgrade."""
    reservations = apps.get_model("reservations", "Reservation")
    reminders = apps.get_model("reservations", "PickupReminder")
    rows = (
        reservations.objects.using(schema_editor.connection.alias)
        .filter(pickup_reminder_queued_at__isnull=False)
        .values(
            "household_id", "listing_id", "listing__pickup_start", "listing__pickup_end"
        )
        .annotate(recorded_at=Min("pickup_reminder_queued_at"))
    )
    for row in rows.iterator():
        reminders.objects.using(schema_editor.connection.alias).get_or_create(
            household_id=row["household_id"],
            listing_id=row["listing_id"],
            pickup_start=row["listing__pickup_start"],
            pickup_end=row["listing__pickup_end"],
            defaults={"created_at": row["recorded_at"]},
        )


class Migration(migrations.Migration):
    dependencies = [("reservations", "0003_reservation_pickup_reminder_queued_at")]

    operations = [
        migrations.CreateModel(
            name="PickupReminder",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("pickup_start", models.DateTimeField()),
                ("pickup_end", models.DateTimeField()),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("email_log_id", models.UUIDField(blank=True, null=True)),
                (
                    "household",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="households.household",
                    ),
                ),
                (
                    "listing",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="listings.listing",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("household", "listing", "pickup_start", "pickup_end"),
                        name="pickup_reminder_window_uniq",
                    )
                ]
            },
        ),
        migrations.RunPython(preserve_recorded_reminders, migrations.RunPython.noop),
    ]
