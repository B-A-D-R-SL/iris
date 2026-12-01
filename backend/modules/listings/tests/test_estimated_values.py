# AI contribution: 50% or more AI-generated
"""US-40 estimated value of listings, read from the database."""

from typing import Any, cast
from uuid import uuid4

import pytest

from modules.categories.models import Category
from modules.categories.tests.factories import CategoryFactory
from modules.listings.models import Listing, ListingStatus
from modules.listings.queries import estimated_values
from modules.listings.tests.factories import ListingFactory

pytestmark = pytest.mark.django_db


def category(**values: Any) -> Category:
    return cast(Category, CategoryFactory(**values))


def listing(**values: Any) -> Listing:
    return cast(Listing, ListingFactory(**values))


# rule: BR-LIST-006
def test_us40_uses_the_store_value_or_the_category_default() -> None:
    bakery = category(code="bakery", default_value_cents=400)
    typed = listing(category=bakery, quantity_total=10, estimated_value_cents=250)
    empty = listing(category=bakery, quantity_total=10)

    values = estimated_values([typed.pk, empty.pk])

    assert values == {
        typed.pk: {
            "unit_value_cents": 250,
            "total_value_cents": 2_500,
            "is_default": False,
            "category_code": "bakery",
        },
        empty.pk: {
            "unit_value_cents": 400,
            "total_value_cents": 4_000,
            "is_default": True,
            "category_code": "bakery",
        },
    }


# rule: BR-LIST-006
def test_us40_a_typed_zero_is_not_replaced_by_the_default() -> None:
    free = listing(category=category(default_value_cents=400), estimated_value_cents=0)

    value = estimated_values([free.pk])[free.pk]

    assert value["unit_value_cents"] == 0
    assert value["total_value_cents"] == 0
    assert value["is_default"] is False


# rule: BR-LIST-006
def test_us40_a_new_category_default_revalues_only_listings_without_a_value() -> None:
    goods = category(default_value_cents=400)
    typed = listing(category=goods, quantity_total=2, estimated_value_cents=300)
    empty = listing(category=goods, quantity_total=2)

    goods.default_value_cents = 700
    goods.save()
    values = estimated_values([typed.pk, empty.pk])

    assert values[typed.pk]["total_value_cents"] == 600
    assert values[empty.pk]["total_value_cents"] == 1_400
    empty.refresh_from_db()
    assert empty.estimated_value_cents is None


@pytest.mark.parametrize("status", list(ListingStatus))
def test_us40_values_listings_of_every_status(status: ListingStatus) -> None:
    ended = listing(status=status, estimated_value_cents=100, quantity_total=3)

    assert estimated_values([ended.pk])[ended.pk]["total_value_cents"] == 300


def test_us40_leaves_out_unknown_listings() -> None:
    known = listing()

    assert set(estimated_values([known.pk, uuid4()])) == {known.pk}
    assert estimated_values([]) == {}


def test_us40_values_many_listings_in_one_query(django_assert_num_queries: Any) -> None:
    ids = [listing().pk for _ in range(5)]

    with django_assert_num_queries(1):
        values = estimated_values(iter(ids))

    assert set(values) == set(ids)
