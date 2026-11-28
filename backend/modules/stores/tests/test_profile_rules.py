# AI contribution: 50% or more AI-generated
"""US-15 legacy display retains meaningful hours without changing stored values."""

import pytest

from modules.stores.domain.profile_rules import profile_hours


@pytest.mark.parametrize(
    "value,expected",
    [
        ({}, {}),
        (None, {}),
        ("", {}),
        (["unsupported"], {}),
        ("Weekdays 9 to 5", {"notes": "Weekdays 9 to 5"}),
        ({"notes": "Lun-ven"}, {"notes": "Lun-ven"}),
        ({"mon": None}, {"mon": None}),
        (
            {"mon": {"open": "09:00", "close": "17:00"}},
            {"mon": {"open": "09:00", "close": "17:00"}},
        ),
        ({"monday": "09:00-17:00"}, {"notes": "monday: 09:00-17:00"}),
        ({"mon": [["09:00", "17:00"]]}, {"notes": "mon: 09:00–17:00"}),
        ({"mon": {"open": 9, "close": 17}}, {}),
        ({"notes": "Original", "holiday": "Closed"}, {"notes": "Original"}),
        ({"notes": 5}, {}),
        ({"mon": [3, ["09:00"], [1, 2]]}, {}),
    ],
)
def test_profile_hours_handles_canonical_unset_and_legacy_values(value, expected):
    assert profile_hours(value) == expected
