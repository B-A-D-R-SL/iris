# AI contribution: 50% or more AI-generated
"""US-15 legacy display retains meaningful hours without changing stored values."""

import pytest

from modules.stores.domain.profile_rules import opening_hours_version, profile_hours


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


def test_hours_version_is_stable_across_order_but_tracks_persisted_hours():
    first = {"mon": {"open": "09:00", "close": "17:00"}, "notes": "Original"}
    reordered = {"notes": "Original", "mon": {"close": "17:00", "open": "09:00"}}
    version = opening_hours_version(first)
    assert len(version) == 64
    assert version == opening_hours_version(reordered)
    assert version != opening_hours_version(first | {"notes": "Changed"})
    assert version != opening_hours_version(first | {"mon": None})


@pytest.mark.parametrize(
    "hours",
    ["Weekdays 9 to 5", {"monday": "09:00-17:00"}, {"mon": [["09:00", "17:00"]]}],
)
def test_hours_version_reflects_raw_storage_not_only_the_legacy_display(hours):
    assert opening_hours_version(hours) != opening_hours_version(profile_hours(hours))
