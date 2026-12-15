# AI contribution: 50% or more AI-generated
"""Public write interfaces for reservations.

Reserving a unit (US-41) with its confirmation email (US-42), pickup
confirmation (US-44) and cancellation when a household is suspended (US-32) or
its store is deactivated (US-14).
Expired pickup windows are closed by the US-46 maintenance job.
"""

import logging
import secrets
from collections import defaultdict
from dataclasses import replace
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from modules.households import queries as household_queries
from modules.households import services as household_services
from modules.listings import queries as listing_queries
from modules.listings import services as listing_services
from modules.notifications import services as notification_services
from modules.reservations.domain import limits, pickup
from modules.reservations.domain.codes import Chooser, new_pickup_code
from modules.reservations.domain.confirmation import confirmation_context
from modules.reservations.domain.pickup import PickupRefused
from modules.reservations.models import (
    MadeByType,
    PickupReminder,
    Reservation,
    ReservationStatus,
)
from modules.reservations.permissions import pickup_store_id
from modules.reservations.queries import Pickup, confirmable_pickup
from modules.rules import queries as rule_queries

logger = logging.getLogger(__name__)

# Bound both types of row locks held by a single expiry transaction.
PICKUP_EXPIRY_BATCH_SIZE = 100


def close_expired_pickups(*, now: datetime) -> tuple[int, int]:
    """Return counts of new no-shows and newly closed listings across batches."""
    no_shows = closed = 0
    while True:
        batch_no_shows, batch_closed = _close_expired_pickup_batch(now=now)
        no_shows += batch_no_shows
        closed += batch_closed
        if max(batch_no_shows, batch_closed) < PICKUP_EXPIRY_BATCH_SIZE:
            return no_shows, closed


@transaction.atomic
def _close_expired_pickup_batch(*, now: datetime) -> tuple[int, int]:
    """Process available rows, leaving busy listings and claims for another sweep."""
    # Follow cancellation's listing-first lock order. A reservation in flight
    # keeps its listing locked, so the sweep can process other listings first.
    closed = listing_services.close_expired_listings(
        now=now, limit=PICKUP_EXPIRY_BATCH_SIZE
    )
    reservation_ids = list(
        Reservation.objects.select_for_update(skip_locked=True)
        .filter(
            status=ReservationStatus.RESERVED,
            listing_id__in=listing_queries.closed_pickup_listing_ids(now),
        )
        .order_by("pk")
        .values_list("pk", flat=True)[:PICKUP_EXPIRY_BATCH_SIZE]
    )
    no_shows = Reservation.objects.filter(pk__in=reservation_ids).update(
        status=ReservationStatus.NO_SHOW, updated_at=now
    )
    # US-54 (#534) will record strikes through the priority service for new no-shows.
    return no_shows, closed


@transaction.atomic
def _queue_pickup_reminder(
    reservation_id: UUID, household_id: UUID, listing_id: UUID, *, now: datetime | None
) -> bool:
    """Serialize issuance with pickup/cancellation and other reminder scans."""
    # Receipt FK checks need parent locks too: never hold the reservation while
    # waiting for parents held by suspension or store deactivation.
    contact = household_services.lock_email_contact(household_id)
    if contact is None:
        return False
    listing_services.lock_listings([listing_id])
    reservation = (
        Reservation.objects.select_for_update(skip_locked=True)
        .filter(
            pk=reservation_id,
            household_id=household_id,
            listing_id=listing_id,
            status=ReservationStatus.RESERVED,
            pickup_reminder_queued_at__isnull=True,
        )
        .first()
    )
    if reservation is None:
        return False
    moment = timezone.now() if now is None else now
    details = listing_queries.pickup_reminder_details(reservation.listing_id, moment)
    if details is None:
        return False
    email, language = contact
    reminder, created = PickupReminder.objects.get_or_create(
        household_id=reservation.household_id,
        listing_id=reservation.listing_id,
        pickup_start=details["pickup_start"],
        pickup_end=details["pickup_end"],
        defaults={"created_at": moment},
    )
    if created:
        _record_pickup_email(reminder, email, language, details)
    Reservation.objects.filter(pk=reservation.pk).update(
        pickup_reminder_queued_at=moment, updated_at=moment
    )
    return created


def _record_pickup_email(
    reminder: PickupReminder, email: str, language: str, details: dict[str, Any]
) -> None:
    log = notification_services.send(
        email,
        "pickup_window_open",
        {
            "language": language,
            "store_name": details["store_name"],
            "listing_title": details["title"],
            "pickup_end": details["pickup_end"].isoformat(),
        },
    )
    reminder.email_log_id = log.pk
    reminder.save(update_fields=["email_log_id"])
    transaction.on_commit(
        lambda: logger.info(
            "pickup_reminder_recorded", extra={"event": "pickup_reminder_recorded"}
        )
    )


def queue_pickup_reminders(*, now: datetime | None = None) -> int:
    """BR-NOTIF-005: issue one reminder per household/listing pickup window.

    Each reservation commits separately. A later database failure can be retried
    by the next scan without reissuing earlier messages. Files without email are
    excluded before locking; a newly added contact can qualify in a later scan.
    Notification failures follow BR-NOTIF-002 and remain in EmailLog.
    """
    moment = timezone.now() if now is None else now
    if timezone.is_naive(moment):
        raise ValueError("The supplied clock must be timezone-aware.")
    reservation_ids = (
        Reservation.objects.filter(
            status=ReservationStatus.RESERVED,
            pickup_reminder_queued_at__isnull=True,
            household_id__in=household_queries.households_with_email().values("pk"),
            listing_id__in=listing_queries.pickup_reminder_listings(moment).values(
                "pk"
            ),
        )
        .order_by("pk")
        .values_list("pk", "household_id", "listing_id")
    )
    return sum(
        _queue_pickup_reminder(reservation_id, household_id, listing_id, now=now)
        for reservation_id, household_id, listing_id in reservation_ids.iterator()
    )


@transaction.atomic
def confirm_pickup(
    reservation_id: UUID, staff: Any, *, now: datetime | None = None
) -> Pickup:
    """Mark a reservation picked up, with who and when, exactly once.

    The row is locked, then the store, status and pickup window are checked
    again (BR-RES-001, BR-RES-002), so a double tap or two counters confirming
    at once give one pickup and one ``already_picked_up``. Listing stock is not
    changed: the units stay taken (BR-RES-005).
    """
    listings = listing_queries.pickup_listings(pickup_store_id(staff))
    reservation = (
        Reservation.objects.select_for_update()
        .filter(pk=reservation_id, listing_id__in=listings.values("id"))
        .first()
    )
    if reservation is None:
        raise PickupRefused(pickup.UNKNOWN_RESERVATION)
    # Waiting for the row lock can cross the pickup deadline.
    moment = timezone.now() if now is None else now
    shown = confirmable_pickup(
        reservation, listings.get(id=reservation.listing_id), now=moment
    )

    reservation.status = ReservationStatus.PICKED_UP
    reservation.picked_up_at = moment
    reservation.confirmed_by = staff
    reservation.save(update_fields=["status", "picked_up_at", "confirmed_by"])
    transaction.on_commit(
        lambda: logger.info("pickup_confirmed", extra={"event": "pickup_confirmed"})
    )
    return replace(shown, status=reservation.status, picked_up_at=moment)


def cancel_open_for_household(household_id: UUID) -> int:
    """Cancel every reserved claim without a late-cancellation strike.

    Locks the listings first, then the reservations: the same order as store
    deactivation, so a suspension and a deactivation touching the same
    reservation wait for each other instead of deadlocking (US-14 review).
    The caller holds the household row, so no new claim appears meanwhile.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("Reservation cancellation must run inside a transaction.")
    listing_ids = sorted(
        set(
            Reservation.objects.filter(
                household_id=household_id, status=ReservationStatus.RESERVED
            ).values_list("listing_id", flat=True)
        )
    )
    listing_services.lock_listings(listing_ids)
    reservations = list(
        Reservation.objects.select_for_update()
        .filter(household_id=household_id, status=ReservationStatus.RESERVED)
        .order_by("pk")
    )
    released: dict[UUID, int] = defaultdict(int)
    for reservation in reservations:
        released[reservation.listing_id] += reservation.quantity
    for listing_id, quantity in sorted(released.items()):
        listing_services.release_units(listing_id, quantity)
    if reservations:
        Reservation.objects.filter(pk__in=[item.pk for item in reservations]).update(
            status=ReservationStatus.CANCELLED, late_cancel=False
        )
    return len(reservations)


def cancel_for_cancelled_listings(listing_ids: list[UUID], *, store_name: str) -> int:
    """Cancel the reserved claims on listings a deactivated store lost (US-14).

    Each one becomes ``cancelled_by_store`` with no late-cancellation strike,
    and its household gets one email naming the quantity, listing and store.
    Households without an email address are skipped. The units are not given
    back: the listings are already cancelled. Runs in the caller's transaction,
    so the emails are queued only if the deactivation commits.
    """
    if not connection.in_atomic_block:
        raise RuntimeError("Reservation cancellation must run inside a transaction.")
    reservations = list(
        Reservation.objects.select_for_update()
        .filter(listing_id__in=listing_ids, status=ReservationStatus.RESERVED)
        .order_by("pk")
    )
    if not reservations:
        return 0
    # rule: BR-STORE-003 cancelled by the store, never a strike for the household.
    Reservation.objects.filter(pk__in=[item.pk for item in reservations]).update(
        status=ReservationStatus.CANCELLED_BY_STORE, late_cancel=False
    )
    titles = listing_queries.cancellation_details(listing_ids)
    contacts = household_queries.email_contacts(
        {reservation.household_id for reservation in reservations}
    )
    for reservation in reservations:
        email, language = contacts.get(reservation.household_id, (None, "fr"))
        if not email:
            continue
        notification_services.send(
            email,
            "reservation_cancelled_by_store",
            {
                "language": language,
                "store_name": store_name,
                "listing_title": titles[reservation.listing_id],
                "quantity": str(reservation.quantity),
            },
        )
    return len(reservations)


# Refusal codes the API turns into a status and a translated message.
HOUSEHOLD_NOT_APPROVED = "household_not_approved"
RESERVATIONS_UNAVAILABLE = "reservations_unavailable"
LISTING_NOT_AVAILABLE = "listing_not_available"
SOLD_OUT = "sold_out"
NOT_ENOUGH_UNITS = "not_enough_units"
QUANTITY_OVER_LISTING_LIMIT = limits.QUANTITY_OVER_LISTING_LIMIT
TOO_MANY_ACTIVE_RESERVATIONS = limits.TOO_MANY_ACTIVE_RESERVATIONS
PICKUP_CODE_UNAVAILABLE = "pickup_code_unavailable"

# A clash is about 1 in 887 million per reservation on a listing, so five
# tries in a row failing means something else is wrong.
CODE_ATTEMPTS = 5
CODE_CONSTRAINT = "reservations_listing_pickup_code_uniq"


class ReservationRefused(Exception):
    """The reservation was not made; ``code`` says why. Nothing was changed."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _max_active(now: datetime) -> int:
    """The ``reservations`` rule in effect; refuse when there is none."""
    rules = rule_queries.active("reservations", at=now)
    if rules is None:
        raise ReservationRefused(RESERVATIONS_UNAVAILABLE)
    try:
        return limits.read_max_active(rules.values)
    except limits.ReservationRulesInvalid as exc:
        raise ReservationRefused(RESERVATIONS_UNAVAILABLE) from exc


def _holding(household_id: UUID, listing_id: UUID) -> limits.Holding:
    """What the household holds now; only ``reserved`` counts as active."""
    totals = Reservation.objects.filter(
        household_id=household_id, status=ReservationStatus.RESERVED
    ).aggregate(
        active=Count("id"),
        on_listing=Sum("quantity", filter=Q(listing_id=listing_id), default=0),
    )
    return limits.Holding(
        active_reservations=totals["active"],
        quantity_on_listing=totals["on_listing"],
    )


def _is_code_clash(exc: IntegrityError) -> bool:
    """True when the insert failed only because the pickup code was taken."""
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None) == CODE_CONSTRAINT


def _insert(
    user: Any, household_id: UUID, listing_id: UUID, quantity: int, choose: Chooser
) -> Reservation:
    """Save the reservation, drawing a new code if one is already used."""
    for _attempt in range(CODE_ATTEMPTS):
        try:
            # A savepoint: a code clash undoes only this insert, not the units.
            with transaction.atomic():
                return Reservation.objects.create(
                    listing_id=listing_id,
                    household_id=household_id,
                    quantity=quantity,
                    pickup_code=new_pickup_code(choose),
                    status=ReservationStatus.RESERVED,
                    made_by_type=MadeByType.HOUSEHOLD,
                    made_by=user,
                )
        except IntegrityError as exc:
            if not _is_code_clash(exc):
                raise
    raise ReservationRefused(PICKUP_CODE_UNAVAILABLE)


def _check_request(
    household_id: UUID, listing_id: UUID, quantity: int, moment: datetime
) -> None:
    """Every refusal that needs no change: rules, listing, limits and stock.

    Runs after the household lock and before any write, so a refusal leaves
    nothing to undo. The order sets which reason the household hears first.
    """
    max_active = _max_active(moment)
    listing = listing_queries.reservable_listing(household_id, listing_id, moment)
    if listing is None:
        raise ReservationRefused(LISTING_NOT_AVAILABLE)
    if listing["units_left"] == 0:
        raise ReservationRefused(SOLD_OUT)
    reasons = limits.refusals(
        quantity,
        _holding(household_id, listing_id),
        max_per_household=listing["max_per_household"],
        max_active=max_active,
    )
    if reasons:
        raise ReservationRefused(reasons[0])
    if quantity > listing["units_left"]:
        raise ReservationRefused(NOT_ENOUGH_UNITS)


def _lost_race_refusal(household_id: UUID, listing_id: UUID, moment: datetime) -> str:
    """Why the conditional update took nothing, read again in this transaction.

    Another reservation, or the store, changed the listing after the checks:
    "not enough" while units remain, so the household can ask for fewer;
    "sold out" when none do; "not available" when it closed or its pickup ended.
    """
    # rule: BR-RES-009 the refusal says what is left after the race.
    listing = listing_queries.reservable_listing(household_id, listing_id, moment)
    if listing is None:
        return LISTING_NOT_AVAILABLE
    if listing["units_left"] == 0:
        return SOLD_OUT
    return NOT_ENOUGH_UNITS


@transaction.atomic
def reserve(
    user: Any,
    household_id: UUID,
    listing_id: UUID,
    quantity: int,
    *,
    now: datetime | None = None,
    choose: Chooser = secrets.choice,
) -> Reservation:
    """Reserve ``quantity`` units of a listing for a household, all or nothing.

    ``user`` is the signed-in account holder making the reservation. Raises
    ReservationRefused, with nothing changed, when the household is not
    approved (BR-RES-006), the listing cannot be reserved, a limit is reached
    (BR-RES-007, BR-RES-008) or the units are gone (BR-RES-009). Otherwise the
    units are taken and the reservation saved with a new pickup code
    (BR-RES-010) in one transaction.
    """
    if quantity < 1:
        raise ValueError("quantity must be 1 or more.")

    # 1. Lock the household first, so its reservations run one at a time.
    # rule: BR-RES-006 only an approved household that has not expired.
    if not household_services.lock_approved_household(household_id, at=now):
        raise ReservationRefused(HOUSEHOLD_NOT_APPROVED)
    # The time is read after the lock: waiting for it must not let a request
    # pass a file expiry or a pickup end that came meanwhile.
    moment = timezone.now() if now is None else now
    # US-54 (#534) adds the check that refuses a household blocked by strikes.

    # 2. Every check that needs no change. Nothing has been changed yet.
    _check_request(household_id, listing_id, quantity, moment)

    # 3. Take the units and save the reservation together.
    if not listing_services.take_units(listing_id, quantity, now=moment):
        # Someone else changed the listing between the read above and this update.
        raise ReservationRefused(_lost_race_refusal(household_id, listing_id, moment))
    reservation = _insert(user, household_id, listing_id, quantity, choose)
    _send_confirmation(user, reservation)
    # No names, codes or IDs in the log line.
    transaction.on_commit(
        lambda: logger.info("reservation_created", extra={"event": "created"})
    )
    return reservation


def _send_confirmation(user: Any, reservation: Reservation) -> None:
    """Email the pickup details to the account that reserved (US-42).

    It goes to that account's address, in the language it chose (US-08).
    ``send`` queues it only if the reservation commits, and a delivery problem
    is recorded in the email log without undoing the reservation.
    """
    details = listing_queries.confirmation_details(reservation.listing_id)
    context = confirmation_context(
        details, quantity=reservation.quantity, pickup_code=reservation.pickup_code
    )
    notification_services.send(user, "reservation_confirmed", context)
