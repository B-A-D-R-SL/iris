# AI contribution: 50% or more AI-generated
"""US-40 valuation rule that needs no database: what a listing is worth."""


def unit_value_cents(entered: int | None, category_default: int) -> int:
    """The estimated value of one unit, in cents.

    The store's own value wins when it typed one, including 0 (goods it
    values at nothing). Only an empty value falls back to the category's
    default, which is never saved on the listing, so a later change to the
    default re-values listings that have no value of their own.
    """
    # rule: BR-LIST-006 the store's value per unit, otherwise the category default.
    return category_default if entered is None else entered


def value_cents(unit_value: int, units: int) -> int:
    """The value of ``units`` units: the listing total, or the units picked up."""
    # rule: BR-LIST-006 a listing's value is the unit value times the quantity.
    return unit_value * units
