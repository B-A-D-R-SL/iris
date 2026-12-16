# AI contribution: 50% or more AI-generated
"""Cancellation checks for US-43. Plain values: no Django and no database."""

from datetime import datetime

# Refusal codes. The API returns them as ``code`` so the screen can show its
# own French or English text for each one.
UNKNOWN_RESERVATION = "unknown_reservation"
ALREADY_PICKED_UP = "already_picked_up"
ALREADY_CANCELLED = "already_cancelled"
WINDOW_ENDED = "window_ended"


class CancellationRefused(Exception):
    """The reservation was not cancelled; ``code`` says why. Nothing was changed."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def is_late(now: datetime, pickup_start: datetime, pickup_end: datetime) -> bool:
    """True when cancelling at ``now`` is late: the pickup window has started.

    Both ends of the window are included, as for confirming a pickup
    (BR-RES-002). Once it has ended there is nothing left to cancel.
    """
    if any(value.utcoffset() is None for value in (now, pickup_start, pickup_end)):
        raise ValueError("Pickup times must be timezone-aware.")
    # rule: BR-RES-015 no cancellation after the window.
    if now > pickup_end:
        raise CancellationRefused(WINDOW_ENDED)
    # rule: BR-RES-016 late from the first moment of the window.
    return now >= pickup_start
