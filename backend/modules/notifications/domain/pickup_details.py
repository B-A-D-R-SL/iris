# AI contribution: 50% or more AI-generated
"""How a reservation's pickup reads in an email (US-42). Plain Python, no Django.

Dates and times are in Montréal time and follow the household screens
(frontend ``listingFormat.ts``): "16 h" or "16 h 30" in French, "4 p.m." or
"4:30 p.m." in English, and the address "1234, rue Exemple, local 101,
Montréal H2X 1Y4". Day and month names are written out here, so the result
does not depend on the worker's locale.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

MONTREAL = ZoneInfo("America/Montreal")

_DAYS = {
    "fr": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
    "en": (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ),
}
_MONTHS = {
    "fr": (
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ),
    "en": (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ),
}
# The store's unit, as on the listing detail screen (household.listingDetail.unit).
_UNIT_LABELS = {"fr": "local", "en": "unit"}
# An ISO 8601 moment is about 32 characters; refuse anything far longer unparsed.
_MOMENT_MAX_LENGTH = 40
# Hours on a 12-hour clock, for English times.
_HALF_DAY = 12
# Montréal's zone, by whether summer time applies: written only after a time
# that happens twice, when the clocks go back (1 h to 2 h on that night).
_ZONE_LABELS = {
    "fr": {True: "HAE", False: "HNE"},
    "en": {True: "EDT", False: "EST"},
}


def _checked(language: str) -> str:
    if language not in _DAYS:
        raise ValueError("Unsupported email language")
    return language


def parse_moment(value: str) -> datetime:
    """An ISO 8601 moment with its UTC offset; ValueError for anything else."""
    if len(value) > _MOMENT_MAX_LENGTH:
        raise ValueError("Invalid pickup moment")
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None:
        raise ValueError("Invalid pickup moment")
    return moment


def _date(moment: datetime, language: str) -> str:
    """'samedi 12 décembre 2026' (and '1er' for the first) or 'Saturday, December 12, 2026'."""
    day = _DAYS[language][moment.weekday()]
    month = _MONTHS[language][moment.month - 1]
    if language == "fr":
        number = "1er" if moment.day == 1 else str(moment.day)
        return f"{day} {number} {month} {moment.year}"
    return f"{day}, {month} {moment.day}, {moment.year}"


def _repeated(moment: datetime) -> bool:
    """True when this Montréal clock time happens twice (the clocks go back)."""
    return moment.replace(fold=1 - moment.fold).utcoffset() != moment.utcoffset()


def _clock(moment: datetime, language: str) -> str:
    """'16 h' or '16 h 30' in French; '4 p.m.', '4:30 p.m.' or '12 a.m.' in English."""
    if language == "fr":
        if moment.minute:
            return f"{moment.hour} h {moment.minute:02d}"
        return f"{moment.hour} h"
    hour = moment.hour % _HALF_DAY or _HALF_DAY
    minutes = f":{moment.minute:02d}" if moment.minute else ""
    suffix = "a.m." if moment.hour < _HALF_DAY else "p.m."
    return f"{hour}{minutes} {suffix}"


def _time(moment: datetime, language: str) -> str:
    """The clock time, with the zone only when that time happens twice that night.

    '1 h 30 HAE' (summer time) or '1 h 30 HNE'; '1:30 a.m. EDT' or '1:30 a.m. EST'.
    """
    clock = _clock(moment, language)
    if not _repeated(moment):
        return clock
    return f"{clock} {_ZONE_LABELS[language][bool(moment.dst())]}"


def format_pickup_window(start: datetime, end: datetime, language: str) -> str:
    """The pickup window in Montréal time, in French or English.

    'samedi 12 décembre 2026, de 16 h à 18 h', or 'Saturday, December 12, 2026,
    from 4 p.m. to 6 p.m.'. A window that ends on a later day names both days,
    and a time in the hour that repeats when the clocks go back names its zone.
    """
    language = _checked(language)
    first = start.astimezone(MONTREAL)
    last = end.astimezone(MONTREAL)
    if first.date() == last.date():
        if language == "fr":
            return f"{_date(first, language)}, de {_time(first, language)} à {_time(last, language)}"
        return f"{_date(first, language)}, from {_time(first, language)} to {_time(last, language)}"
    if language == "fr":
        return (
            f"du {_date(first, language)}, {_time(first, language)}, "
            f"au {_date(last, language)}, {_time(last, language)}"
        )
    return (
        f"from {_date(first, language)}, {_time(first, language)}, "
        f"to {_date(last, language)}, {_time(last, language)}"
    )


def format_store_address(
    *,
    street_number: str,
    street_name: str,
    unit: str | None,
    city: str,
    postal_code: str,
    language: str,
) -> str:
    """'1234, rue Exemple, local 101, Montréal H2X 1Y4'; the unit only when there is one."""
    language = _checked(language)
    parts = [f"{street_number}, {street_name}"]
    if unit:
        parts.append(f"{_UNIT_LABELS[language]} {unit}")
    parts.append(f"{city} {postal_code}")
    return ", ".join(parts)
