# AI contribution: 50% or more AI-generated
"""US-40 valuation rule, without the database."""

import pytest

from modules.listings.domain.valuation import unit_value_cents, value_cents
from modules.listings.models import MAX_ESTIMATED_VALUE_CENTS, MAX_QUANTITY


# rule: BR-LIST-006
@pytest.mark.parametrize(
    ("entered", "category_default", "expected"),
    [
        pytest.param(250, 400, 250, id="the store's value"),
        pytest.param(None, 400, 400, id="empty uses the category default"),
        pytest.param(0, 400, 0, id="a typed zero stays zero"),
        pytest.param(None, 0, 0, id="a category default of zero"),
        pytest.param(
            MAX_ESTIMATED_VALUE_CENTS,
            400,
            MAX_ESTIMATED_VALUE_CENTS,
            id="largest value",
        ),
    ],
)
def test_us40_unit_value_prefers_the_store_value(
    entered: int | None, category_default: int, expected: int
) -> None:
    assert unit_value_cents(entered, category_default) == expected


# rule: BR-LIST-006
@pytest.mark.parametrize(
    ("unit_value", "units", "expected"),
    [
        pytest.param(400, 10, 4_000, id="unit value times quantity"),
        pytest.param(400, 1, 400, id="one unit"),
        pytest.param(400, 0, 0, id="no units picked up"),
        pytest.param(0, 10, 0, id="goods worth nothing"),
        pytest.param(
            MAX_ESTIMATED_VALUE_CENTS,
            MAX_QUANTITY,
            99_900_000,
            id="largest value and quantity",
        ),
    ],
)
def test_us40_value_is_unit_value_times_units(
    unit_value: int, units: int, expected: int
) -> None:
    assert value_cents(unit_value, units) == expected
