# AI contribution: 50% or more AI-generated
"""When a household file expires. Plain dates, no database and no Django.

US-18's approval service and the seed command both call these functions, so
the length of an approved file lives in one place. The month count comes from
the ``file_validity.approved_months`` rule; callers pass it in.
"""

import calendar
from datetime import UTC, datetime, time, timedelta
from math import ceil
from zoneinfo import ZoneInfo

# Household.Status in models.py builds its choices from these.
STATUS_APPROVED = "approved"
STATUS_RENEWAL_NEEDED = "renewal_needed"
STATUS_SUSPENDED = "suspended"


def is_nightly_expiry_tick(scheduled_at: datetime) -> bool:
    """Select 02:00 Montreal, or 03:00 when the spring clock skips 02:00.

    Procrastinate 3.10 schedules in UTC. Compare instants after converting the
    local 02:00 back to UTC, which also resolves the nonexistent spring hour.
    """
    if scheduled_at.tzinfo is None:
        raise ValueError("scheduled_at must be timezone-aware.")
    local = scheduled_at.astimezone(ZoneInfo("America/Montreal"))
    due = local.replace(hour=2, minute=0, second=0, microsecond=0, fold=0)
    return scheduled_at.astimezone(UTC) == due.astimezone(UTC)


class InvalidApprovedMonths(ValueError):
    """``file_validity.approved_months`` is not a whole number of months above zero."""


def add_months(moment: datetime, months: int) -> datetime:
    """Move a timezone-aware instant forward by whole calendar months.

    The calendar is the one of ``moment``'s own timezone, so pass a Montreal
    local time: 30 January 22:00 in Montreal is already 31 January in UTC, and
    one month later it would land on 27 February instead of 28 February.
    31 January plus one month is 28 February, or 29 February in a leap year.
    The time of day and the timezone stay as they were.
    """
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware.")
    month_index = moment.month - 1 + months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(moment.day, last_day)
    return moment.replace(year=year, month=month, day=day)


def approved_expiry(approved_at: datetime, approved_months: object) -> datetime:
    """Expiry of a file approved at ``approved_at`` (a Montreal local time).

    The rule schema sets the real minimum. This only refuses values that would
    break the date math.
    """
    if type(approved_months) is not int or approved_months <= 0:
        raise InvalidApprovedMonths("approved_months must be a positive integer.")
    return add_months(approved_at, approved_months)


def expiry_days_left(expires_at: datetime, local_now: datetime) -> int:
    """Count calendar days in the same timezone as the displayed expiry date."""
    expiry_date = expires_at.astimezone(local_now.tzinfo).date()
    return max(0, (expiry_date - local_now.date()).days)


def expiry_refresh_delay_ms(
    local_now: datetime, *, next_change_at: datetime | None = None
) -> int:
    """Wait until the next local day or an earlier scheduled change."""
    tomorrow = local_now.date() + timedelta(days=1)
    midnight = datetime.combine(tomorrow, time.min, local_now.tzinfo).astimezone(UTC)
    next_change = (
        min(midnight, next_change_at.astimezone(UTC)) if next_change_at else midnight
    )
    return ceil((next_change - local_now.astimezone(UTC)) / timedelta(milliseconds=1))


def expiry_for_status(
    status: str,
    moment: datetime,
    *,
    approved_until: datetime,
    renewal_overdue_by: timedelta,
    suspended_for: timedelta,
) -> datetime | None:
    """Expiry stored on a file in this status.

    An approved file lasts until ``approved_until``. A renewal-needed file
    expired ``renewal_overdue_by`` before ``moment``. A suspended file lasts
    ``suspended_for`` after ``moment``. Every other status has no expiry.
    """
    if status == STATUS_RENEWAL_NEEDED:
        return moment - renewal_overdue_by
    if status == STATUS_SUSPENDED:
        return moment + suspended_for
    if status == STATUS_APPROVED:
        return approved_until
    return None
