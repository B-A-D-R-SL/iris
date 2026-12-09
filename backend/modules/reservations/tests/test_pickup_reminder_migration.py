# AI contribution: 50% or more AI-generated
"""Previously issued reminders survive introduction of window-level receipts."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from modules.households.tests.factories import HouseholdFactory
from modules.reservations.tests.factories import ReservationFactory, open_listing


@pytest.mark.django_db(transaction=True)
def test_existing_issuance_timestamps_backfill_one_receipt_per_window() -> None:
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate([("reservations", "0003_reservation_pickup_reminder_queued_at")])
    moment = datetime(2026, 12, 6, 16, tzinfo=UTC)
    try:
        household: Any = HouseholdFactory()
        listing = open_listing(moment)
        for stamp in (moment, moment + timedelta(minutes=1), None):
            ReservationFactory(
                household=household, listing=listing, pickup_reminder_queued_at=stamp
            )
        executor = MigrationExecutor(connection)
        executor.migrate(latest)
        state = executor.loader.project_state(latest).apps
        reminder_model = state.get_model("reservations", "PickupReminder")
        receipt = reminder_model.objects.get()
        assert (receipt.household_id, receipt.listing_id) == (household.pk, listing.pk)
        assert receipt.created_at == moment
        assert receipt.email_log_id is None  # Old timestamps contain no log identifier.
        assert state.get_model("reservations", "Reservation").objects.count() == 3
    finally:
        MigrationExecutor(connection).migrate(latest)
