# AI contribution: 50% or more AI-generated
"""A household cancels its own reservation (US-43).

Cancelling because a household is suspended or a store is deactivated is in
``services.py``.
"""

import logging
from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from modules.listings import queries as listing_queries
from modules.listings import services as listing_services
from modules.reservations.domain import cancellation
from modules.reservations.domain.cancellation import CancellationRefused
from modules.reservations.models import Reservation, ReservationStatus

logger = logging.getLogger(__name__)

# Every status but ``reserved`` is final for the household.
STATUS_REFUSALS = {
    ReservationStatus.PICKED_UP: cancellation.ALREADY_PICKED_UP,
    ReservationStatus.CANCELLED: cancellation.ALREADY_CANCELLED,
    ReservationStatus.CANCELLED_BY_STORE: cancellation.ALREADY_CANCELLED,
    ReservationStatus.NO_SHOW: cancellation.WINDOW_ENDED,
}


@transaction.atomic
def cancel_reservation(
    reservation_id: UUID, household_id: UUID | None, *, now: datetime | None = None
) -> Reservation:
    """Cancel a household's reservation and give its units back, all or nothing.

    Raises CancellationRefused, with nothing changed, when the reservation is
    not this household's, is no longer ``reserved``, or its pickup window has
    ended (BR-RES-015). During the window it is marked ``late_cancel``; the
    units return either way and no strike is recorded (BR-RES-016). The
    household's file status does not matter: cancelling only frees goods.
    """
    if household_id is None:
        raise CancellationRefused(cancellation.UNKNOWN_RESERVATION)
    mine = Reservation.objects.filter(pk=reservation_id, household_id=household_id)
    listing_id = mine.values_list("listing_id", flat=True).first()
    if listing_id is None:
        raise CancellationRefused(cancellation.UNKNOWN_RESERVATION)

    # Listing first, then reservation: the order suspension, store deactivation
    # and the expiry sweep use, so none of them can deadlock with this.
    listing_services.lock_listings([listing_id])
    reservation = mine.select_for_update().get()
    # Waiting for the locks can cross the start or the end of the window.
    moment = timezone.now() if now is None else now

    refusal = STATUS_REFUSALS.get(ReservationStatus(reservation.status))
    if refusal is not None:
        raise CancellationRefused(refusal)
    listing = listing_queries.confirmation_details(listing_id)
    reservation.late_cancel = cancellation.is_late(
        moment, listing["pickup_start"], listing["pickup_end"]
    )
    reservation.status = ReservationStatus.CANCELLED
    listing_services.release_units(listing_id, reservation.quantity)
    reservation.save(update_fields=["status", "late_cancel", "updated_at"])
    # No names, codes or IDs in the log line.
    transaction.on_commit(
        lambda: logger.info(
            "reservation_cancelled", extra={"event": "reservation_cancelled"}
        )
    )
    return reservation
