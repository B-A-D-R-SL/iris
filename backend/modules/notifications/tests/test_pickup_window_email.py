# AI contribution: 50% or more AI-generated
"""Pickup emails identify the item, store and localized Montreal closing time."""

import pytest
from django.test import override_settings
from django.utils import translation

from modules.notifications.rendering import render, validate_context

KEY = "pickup_window_open"
CONTEXT = {
    "store_name": "Synthetic shop",
    "listing_title": "Synthetic bread",
    "pickup_end": "2026-12-06T18:00:00+00:00",
}
pytestmark = pytest.mark.usefixtures("public_origin")


@pytest.fixture
def public_origin():
    with override_settings(PUBLIC_APP_ORIGIN="https://iris.example.test"):
        yield


# rule: BR-NOTIF-003
@pytest.mark.parametrize(
    ("language", "month"), [("fr", "décembre"), ("en", "December")]
)
def test_pickup_details_use_recipient_language_instead_of_worker_locale(
    language: str, month: str
) -> None:
    with translation.override("en" if language == "fr" else "fr"):
        message = render(KEY, language, CONTEXT)
    assert "Synthetic bread" in message.text and "Synthetic shop" in message.text
    assert month in message.text and "13:00 (America/Montreal)" in message.text
    assert "https://iris.example.test/sign-in" in message.text


# rule: BR-NOTIF-003
@pytest.mark.parametrize(
    ("deadline", "hour"),
    [
        ("2026-07-06T18:00:00+00:00", "14:00"),
        ("2026-12-06T18:00:00+00:00", "13:00"),
    ],
)
def test_pickup_deadline_observes_montreal_daylight_saving_time(
    deadline: str, hour: str
) -> None:
    message = render(KEY, "en", CONTEXT | {"pickup_end": deadline})
    assert f"{hour} (America/Montreal)" in message.text


@pytest.mark.parametrize(
    "deadline",
    [
        "not-a-date",
        "2026-12-06T18:00:00",
        "2026-02-30T18:00:00+00:00",
        "x" * 65,
        "2026-12-06T18:00:00+00:00\x00",
    ],
)
def test_invalid_or_naive_pickup_deadlines_are_refused(deadline: str) -> None:
    with pytest.raises(ValueError, match="^Invalid email context value$"):
        validate_context(KEY, CONTEXT | {"pickup_end": deadline})


@pytest.mark.parametrize("field", list(CONTEXT))
def test_each_pickup_detail_is_required(field: str) -> None:
    with pytest.raises(ValueError, match="Invalid email context fields"):
        validate_context(
            KEY, {key: value for key, value in CONTEXT.items() if key != field}
        )


@pytest.mark.parametrize(
    "change", [{"store_name": "x" * 151}, {"listing_title": "x" * 81}]
)
def test_pickup_names_respect_their_model_field_bounds(change: dict[str, str]) -> None:
    with pytest.raises(ValueError, match="Invalid email context value"):
        validate_context(KEY, CONTEXT | change)


def test_pickup_names_are_escaped_once_in_html() -> None:
    message = render(KEY, "en", CONTEXT | {"listing_title": "<b>Bread</b> & food"})
    assert "<b>Bread</b> & food" in message.text
    assert "&lt;b&gt;Bread&lt;/b&gt; &amp; food" in message.html
    assert "<b>Bread</b>" not in message.html
    assert "&amp;lt;b" not in message.html
