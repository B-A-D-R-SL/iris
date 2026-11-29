# AI contribution: 50% or more AI-generated
"""A safe read representation for stored canonical or legacy opening hours."""

import json
from collections.abc import Mapping
from hashlib import sha256

from modules.stores.domain.store_rules import DAYS


def opening_hours_version(value: object) -> str:
    """An opaque, order-independent token for the exact persisted JSON hours."""
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return sha256(encoded.encode("utf-8")).hexdigest()


def profile_hours(value: object) -> dict[str, object]:
    """Expose valid day shapes and preserve other historical shapes as notes."""
    if not value:
        return {}
    if not isinstance(value, Mapping):
        return {"notes": value} if isinstance(value, str) else {}
    result: dict[str, object] = {}
    legacy = []
    for day, hours in value.items():
        if day == "notes":
            continue
        if day in DAYS and (
            hours is None
            or (
                isinstance(hours, Mapping)
                and set(hours) == {"open", "close"}
                and all(isinstance(time, str) for time in hours.values())
            )
        ):
            result[day] = hours
        else:
            text = _legacy_text(hours)
            if text:
                legacy.append(f"{day}: {text}")
    if isinstance(value.get("notes"), str):
        result["notes"] = value["notes"]
    elif legacy:
        result["notes"] = "; ".join(legacy)
    return result


def _legacy_text(hours: object) -> str:
    """Render old free text or lists of time ranges without exposing raw JSON."""
    if isinstance(hours, str):
        return hours
    if isinstance(hours, list):
        ranges = []
        for pair in hours:
            match pair:
                case [str(opens), str(closes)]:
                    ranges.append(f"{opens}–{closes}")
        return ", ".join(ranges)
    return ""
