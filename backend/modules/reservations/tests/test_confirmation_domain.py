# AI contribution: 50% or more AI-generated
"""US-42: what the confirmation email gets about a reservation (pure, no database)."""

from datetime import UTC, datetime
from typing import Any

import pytest

from modules.reservations.domain.confirmation import confirmation_context

LISTING: dict[str, Any] = {
    "title": "Pains de la veille",
    "pickup_start": datetime(2026, 12, 12, 21, tzinfo=UTC),
    "pickup_end": datetime(2026, 12, 12, 23, tzinfo=UTC),
    "store_name": "Boulangerie Exemple",
    "store_street_number": "1234",
    "store_street_name": "rue Exemple",
    "store_unit": "101",
    "store_city": "Montréal",
    "store_postal_code": "H2X 1Y4",
}


# rule: BR-RES-014 what was reserved, the store, the window and the code; text only.
def test_the_context_holds_the_listing_store_window_and_code() -> None:
    context = confirmation_context(LISTING, quantity=2, pickup_code="K7M2QX")

    assert context == {
        "listing_title": "Pains de la veille",
        "quantity": "2",
        "store_name": "Boulangerie Exemple",
        "store_street_number": "1234",
        "store_street_name": "rue Exemple",
        "store_unit": "101",
        "store_city": "Montréal",
        "store_postal_code": "H2X 1Y4",
        "pickup_start": "2026-12-12T21:00:00+00:00",
        "pickup_end": "2026-12-12T23:00:00+00:00",
        "pickup_code": "K7M2QX",
    }
    assert all(isinstance(value, str) for value in context.values())


@pytest.mark.parametrize("unit", ["", None])
def test_a_store_without_a_unit_sends_none(unit: str | None) -> None:
    context = confirmation_context(
        {**LISTING, "store_unit": unit}, quantity=1, pickup_code="ABC234"
    )

    assert "store_unit" not in context


def test_extra_listing_fields_never_reach_the_email() -> None:
    listing = {**LISTING, "store_id": "s-1", "photo_ref": "listings/1.jpg"}

    context = confirmation_context(listing, quantity=1, pickup_code="ABC234")

    assert "store_id" not in context
    assert "photo_ref" not in context
