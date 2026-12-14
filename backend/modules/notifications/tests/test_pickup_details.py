# AI contribution: 50% or more AI-generated
"""US-42: how a reservation's pickup window and store address read in an email."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from modules.notifications.domain.pickup_details import (
    format_pickup_window,
    format_store_address,
    parse_moment,
)


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


# Saturday 12 December 2026, 16:00 to 18:00 in Montréal (UTC-5).
START = _utc("2026-12-12T21:00:00")
END = _utc("2026-12-12T23:00:00")


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("fr", "samedi 12 décembre 2026, de 16 h à 18 h"),
        ("en", "Saturday, December 12, 2026, from 4 p.m. to 6 p.m."),
    ],
)
def test_a_window_on_one_day_names_the_day_once(language: str, expected: str) -> None:
    assert format_pickup_window(START, END, language) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("fr", "samedi 12 décembre 2026, de 16 h 30 à 18 h 05"),
        ("en", "Saturday, December 12, 2026, from 4:30 p.m. to 6:05 p.m."),
    ],
)
def test_minutes_are_written_only_when_there_are_some(
    language: str, expected: str
) -> None:
    start = START + timedelta(minutes=30)
    end = END + timedelta(minutes=5)
    assert format_pickup_window(start, end, language) == expected


# Edge case: the pickup ends after midnight, on the next day.
@pytest.mark.parametrize(
    ("language", "expected"),
    [
        (
            "fr",
            "du samedi 12 décembre 2026, 22 h, au dimanche 13 décembre 2026, 1 h",
        ),
        (
            "en",
            (
                "from Saturday, December 12, 2026, 10 p.m., "
                "to Sunday, December 13, 2026, 1 a.m."
            ),
        ),
    ],
)
def test_a_window_that_ends_the_next_day_names_both_days(
    language: str, expected: str
) -> None:
    start = _utc("2026-12-13T03:00:00")  # 22:00 on the 12th in Montréal
    end = _utc("2026-12-13T06:00:00")  # 01:00 on the 13th
    assert format_pickup_window(start, end, language) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("fr", "samedi 12 décembre 2026, de 0 h à 12 h"),
        ("en", "Saturday, December 12, 2026, from 12 a.m. to 12 p.m."),
    ],
)
def test_midnight_and_noon(language: str, expected: str) -> None:
    start = _utc("2026-12-12T05:00:00")  # 00:00 in Montréal
    assert format_pickup_window(start, start + timedelta(hours=12), language) == (
        expected
    )


# Boundary: the day the clocks go back (1 November 2026) and summer time.
@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (_utc("2026-11-01T21:00:00"), "dimanche 1er novembre 2026, de 16 h à 18 h"),
        (_utc("2026-07-01T20:00:00"), "mercredi 1er juillet 2026, de 16 h à 18 h"),
    ],
)
def test_montreal_time_follows_daylight_saving_and_the_first_is_1er(
    start: datetime, expected: str
) -> None:
    assert format_pickup_window(start, start + timedelta(hours=2), "fr") == expected


# Edge case: on 1 November 2026 the clocks go back at 2 h, so 1 h to 2 h happens
# twice. A time in that hour names its zone; without it, this one-hour window
# would read "from 1:30 to 1:30".
@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("fr", "dimanche 1er novembre 2026, de 1 h 30 HAE à 1 h 30 HNE"),
        ("en", "Sunday, November 1, 2026, from 1:30 a.m. EDT to 1:30 a.m. EST"),
    ],
)
def test_a_time_that_happens_twice_names_its_zone(language: str, expected: str) -> None:
    start = _utc("2026-11-01T05:30:00")  # 1:30, still summer time (UTC-4)
    end = _utc("2026-11-01T06:30:00")  # 1:30 again, standard time (UTC-5)
    assert format_pickup_window(start, end, language) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        # Only the end is in the repeated hour.
        (
            _utc("2026-11-01T04:00:00"),
            _utc("2026-11-01T06:00:00"),
            "dimanche 1er novembre 2026, de 0 h à 1 h HNE",
        ),
        # Only the start is; 2 h happens once, so it needs no zone.
        (
            _utc("2026-11-01T05:00:00"),
            _utc("2026-11-01T07:00:00"),
            "dimanche 1er novembre 2026, de 1 h HAE à 2 h",
        ),
        # The same night, outside the repeated hour: the short form stays.
        (
            _utc("2026-11-01T04:00:00"),
            _utc("2026-11-01T04:45:00"),
            "dimanche 1er novembre 2026, de 0 h à 0 h 45",
        ),
    ],
)
def test_only_the_time_that_happens_twice_names_its_zone(
    start: datetime, end: datetime, expected: str
) -> None:
    assert format_pickup_window(start, end, "fr") == expected


def test_any_offset_is_turned_into_montreal_time() -> None:
    paris = timezone(timedelta(hours=1))
    start = datetime(2026, 12, 12, 22, tzinfo=paris)  # 16:00 in Montréal
    assert format_pickup_window(start, start + timedelta(hours=2), "en") == (
        "Saturday, December 12, 2026, from 4 p.m. to 6 p.m."
    )


@pytest.mark.parametrize(
    ("unit", "language", "expected"),
    [
        ("101", "fr", "1234, rue Exemple, local 101, Montréal H2X 1Y4"),
        ("101", "en", "1234, rue Exemple, unit 101, Montréal H2X 1Y4"),
        (None, "fr", "1234, rue Exemple, Montréal H2X 1Y4"),
        ("", "en", "1234, rue Exemple, Montréal H2X 1Y4"),
    ],
)
def test_the_address_reads_as_on_the_listing_screens(
    unit: str | None, language: str, expected: str
) -> None:
    address = format_store_address(
        street_number="1234",
        street_name="rue Exemple",
        unit=unit,
        city="Montréal",
        postal_code="H2X 1Y4",
        language=language,
    )
    assert address == expected


def test_other_languages_are_refused() -> None:
    with pytest.raises(ValueError, match="Unsupported email language"):
        format_pickup_window(START, END, "es")
    with pytest.raises(ValueError, match="Unsupported email language"):
        format_store_address(
            street_number="1",
            street_name="rue A",
            unit=None,
            city="Laval",
            postal_code="H7A 1A1",
            language="de",
        )


def test_parse_moment_keeps_the_offset() -> None:
    assert parse_moment("2026-12-12T16:00:00-05:00") == START


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-12T16:00:00",  # no offset: which 16:00?
        "not a date",
        "",
        "2026-12-12T16:00:00-05:00" + " " * 20,  # longer than any moment
    ],
)
def test_parse_moment_refuses_anything_but_a_moment_with_its_offset(
    value: str,
) -> None:
    with pytest.raises(ValueError):
        parse_moment(value)
