# AI contribution: 50% or more AI-generated
"""US-42: the reservation confirmation email gives the store, address, window
and code, and no other personal details."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from django.template.base import Lexer, TokenType
from django.test import override_settings

from modules.notifications.rendering import render, validate_context

KEY = "reservation_confirmed"
ORIGIN = "https://iris.example.test"
CONTEXT = {
    "listing_title": "Pains de la veille",
    "quantity": "2",
    "store_name": "Boulangerie Exemple",
    "store_street_number": "1234",
    "store_street_name": "rue Exemple",
    "store_unit": "101",
    "store_city": "Montréal",
    "store_postal_code": "H2X 1Y4",
    # Saturday 12 December 2026, 16:00 to 18:00 in Montréal.
    "pickup_start": "2026-12-12T21:00:00+00:00",
    "pickup_end": "2026-12-12T23:00:00+00:00",
    "pickup_code": "K7M2QX",
}
TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "notifications"
# What the email may show: the context's display fields and the two the worker
# writes from it (BR-RES-014). Anything else in the templates fails below.
SHOWN = {
    "listing_title",
    "quantity",
    "store_name",
    "store_address",
    "pickup_window",
    "pickup_code",
}


@pytest.fixture(autouse=True)
def _public_origin() -> Iterator[None]:
    with override_settings(PUBLIC_APP_ORIGIN=ORIGIN):
        yield


# Acceptance criterion 2: store name, address, pickup window and code.
# rule: BR-RES-014
def test_french_email_gives_store_address_window_and_code() -> None:
    message = render(KEY, "fr", CONTEXT)

    assert message.subject == "Votre réservation Iris est confirmée"
    assert "Votre réservation est confirmée : 2 × Pains de la veille." in message.text
    assert "Commerce : Boulangerie Exemple" in message.text
    assert "Adresse : 1234, rue Exemple, local 101, Montréal H2X 1Y4" in message.text
    assert "Cueillette : samedi 12 décembre 2026, de 16 h à 18 h" in message.text
    assert "Code de cueillette : K7M2QX" in message.text
    assert "Connectez-vous à Iris" in message.text
    assert message.text.rstrip().endswith(f"{ORIGIN}/sign-in")


# rule: BR-RES-014
def test_english_email_gives_store_address_window_and_code() -> None:
    message = render(KEY, "en", CONTEXT)

    assert message.subject == "Your Iris reservation is confirmed"
    assert "Your reservation is confirmed: 2 × Pains de la veille." in message.text
    assert "Store: Boulangerie Exemple" in message.text
    assert "Address: 1234, rue Exemple, unit 101, Montréal H2X 1Y4" in message.text
    assert "Pickup: Saturday, December 12, 2026, from 4 p.m. to 6 p.m." in message.text
    assert "Pickup code: K7M2QX" in message.text
    assert "Sign in to Iris" in message.text


def test_the_html_copy_shows_the_same_details() -> None:
    message = render(KEY, "fr", CONTEXT)

    assert '<html lang="fr">' in message.html
    assert "Code de cueillette : K7M2QX" in message.html
    assert "1234, rue Exemple, local 101, Montréal H2X 1Y4" in message.html
    assert f'href="{ORIGIN}/sign-in"' in message.html


def test_a_store_without_a_unit_has_none_in_its_address() -> None:
    context = {key: value for key, value in CONTEXT.items() if key != "store_unit"}

    message = render(KEY, "fr", context)

    assert "Adresse : 1234, rue Exemple, Montréal H2X 1Y4" in message.text
    assert "local" not in message.text


def test_names_are_escaped_in_html() -> None:
    context = {**CONTEXT, "store_name": "<b>Chez Lou</b>", "listing_title": "A & B"}

    message = render(KEY, "en", context)

    assert "<b>Chez Lou</b>" not in message.html
    assert "&lt;b&gt;Chez Lou&lt;/b&gt;" in message.html
    assert "A &amp; B" in message.html
    assert "Store: <b>Chez Lou</b>" in message.text  # plain text stays as typed


# Acceptance criterion 2, "no other personal details": the templates show only
# the reservation's details, whatever a caller might pass.
@pytest.mark.parametrize("language", ["fr", "en"])
@pytest.mark.parametrize("part", ["subject", "body"])
def test_templates_show_only_the_reservation_details(language: str, part: str) -> None:
    source = (TEMPLATES / language / f"{KEY}_{part}.txt").read_text(encoding="utf-8")
    shown = {
        token.contents.split("|")[0].strip()
        for token in Lexer(source).tokenize()
        if token.token_type == TokenType.VAR
    }
    assert shown <= SHOWN


@pytest.mark.parametrize(
    "field",
    [
        "holder_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "household_id",
        "reservation_id",
        "date_of_birth",
        "store_address",  # written by the worker, never taken from the caller
        "pickup_window",
    ],
)
def test_personal_and_unreviewed_fields_are_refused(field: str) -> None:
    with pytest.raises(ValueError, match="^Invalid email context fields$"):
        validate_context(KEY, {**CONTEXT, field: "Fatou Diallo"})


@pytest.mark.parametrize(
    "missing",
    sorted(key for key in CONTEXT if key != "store_unit"),
)
def test_every_detail_but_the_unit_is_required(missing: str) -> None:
    context = {key: value for key, value in CONTEXT.items() if key != missing}
    with pytest.raises(ValueError, match="^Invalid email context fields$"):
        validate_context(KEY, context)


@pytest.mark.parametrize(
    "change",
    [
        {"pickup_code": "k7m2qx"},  # lowercase
        {"pickup_code": "K7M2Q"},  # 5 characters
        {"pickup_code": "K7M2QXA"},  # 7 characters
        {"pickup_code": "K7M2Q0"},  # 0 is not in the pickup alphabet
        {"pickup_start": "2026-12-12T16:00:00"},  # no offset
        {"pickup_end": "tomorrow"},
        {"pickup_end": "2026-12-12T21:00:00+00:00"},  # ends when it starts
        {"pickup_end": "2026-12-12T20:00:00+00:00"},  # ends before it starts
        {"store_street_name": "x" * 121},
        {"store_unit": "x" * 11},
        {"store_postal_code": "H2X 1Y4 A"},
        {"store_city": "   "},
        {"listing_title": "x" * 81},
        {"quantity": "0"},
        {"quantity": 2},
    ],
)
def test_invalid_details_are_refused_without_exposing_them(change: dict) -> None:
    with pytest.raises(ValueError, match="^Invalid email context value$") as error:
        validate_context(KEY, {**CONTEXT, **change})
    assert str(next(iter(change.values()))) not in str(error.value)


def test_validation_keeps_the_raw_details_for_the_queue() -> None:
    cleaned = validate_context(KEY, {**CONTEXT, "language": "en"})

    assert cleaned == CONTEXT
