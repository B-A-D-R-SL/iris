# AI contribution: 50% or more AI-generated
"""The reservation confirmation email's content (US-42). Plain Python, no Django.

The email gives what was reserved, the store's name and address, the pickup
window and the pickup code. Nothing else: no names, contact details or other
personal details of the household (US-42 acceptance criterion 2). The
notifications module formats the window and the address in the recipient's
language, so the window travels as ISO 8601 moments.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

# The store fields, named as on a browse card (listings.queries.STORE_EXPRESSIONS).
_STORE_FIELDS = (
    "store_name",
    "store_street_number",
    "store_street_name",
    "store_city",
    "store_postal_code",
)


def confirmation_context(
    listing: Mapping[str, Any], *, quantity: int, pickup_code: str
) -> dict[str, str]:
    """The ``reservation_confirmed`` email context for one reservation.

    ``listing`` is ``listings.queries.confirmation_details``: the title, the
    pickup window and the store. ``store_unit`` is left out when the store has
    none, since every context value must hold text.
    """
    start: datetime = listing["pickup_start"]
    end: datetime = listing["pickup_end"]
    context = {
        "listing_title": listing["title"],
        "quantity": str(quantity),
        **{field: listing[field] for field in _STORE_FIELDS},
        "pickup_start": start.isoformat(),
        "pickup_end": end.isoformat(),
        "pickup_code": pickup_code,
    }
    if listing.get("store_unit"):
        context["store_unit"] = listing["store_unit"]
    return context
