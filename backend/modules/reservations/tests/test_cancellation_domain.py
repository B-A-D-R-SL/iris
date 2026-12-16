# AI contribution: 50% or more AI-generated
"""US-43 cancellation rule: before, during and after the pickup window."""

from datetime import UTC, datetime, timedelta

import pytest

from modules.reservations.domain.cancellation import (
    WINDOW_ENDED,
    CancellationRefused,
    is_late,
)

START = datetime(2026, 12, 15, 21, tzinfo=UTC)
END = START + timedelta(hours=2)
TICK = timedelta(microseconds=1)


# rule: BR-RES-016 both ends of the window are included.
@pytest.mark.parametrize(
    ("now", "late"),
    [
        (START - timedelta(days=3), False),
        (START - TICK, False),
        (START, True),
        (START + timedelta(minutes=30), True),
        (END, True),
    ],
    ids=["days-before", "just-before", "at-start", "during", "at-end"],
)
def test_cancelling_is_late_only_from_the_start_of_the_window(
    now: datetime, late: bool
) -> None:
    assert is_late(now, START, END) is late


# rule: BR-RES-015
@pytest.mark.parametrize("now", [END + TICK, END + timedelta(days=1)])
def test_cancelling_after_the_window_is_refused(now: datetime) -> None:
    with pytest.raises(CancellationRefused) as refused:
        is_late(now, START, END)
    assert refused.value.code == WINDOW_ENDED


@pytest.mark.parametrize("position", [0, 1, 2])
def test_times_without_a_timezone_are_rejected(position: int) -> None:
    times = [START, START, END]
    times[position] = times[position].replace(tzinfo=None)
    with pytest.raises(ValueError, match="timezone-aware"):
        is_late(*times)
