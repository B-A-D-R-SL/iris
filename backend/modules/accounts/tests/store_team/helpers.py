# AI contribution: 50% or more AI-generated
"""HTTP inputs shared by the US-06 tests."""

from typing import Any, cast
from uuid import uuid4

from rest_framework.test import APIClient

from modules.accounts.models import User
from modules.accounts.tests.factories import UserFactory
from modules.stores.models import Store
from modules.stores.tests.factories import StoreFactory

URL = "/api/store/team/"
INVITE = {
    "first_name": "Generated",
    "last_name": "Example",
    "email": "new-team-member@example.test",
    "role": "store_staff",
}


def make_user(**fields: Any) -> User:
    """Expose the factory's saved User result to static type checking."""
    return cast(User, UserFactory(**fields))


def make_store(**fields: Any) -> Store:
    """Expose the factory's saved Store result to static type checking."""
    return cast(Store, StoreFactory(**fields))


def member_url(member_id: Any) -> str:
    return f"{URL}{member_id}/"


def request(client: APIClient, method: str, **headers: Any) -> Any:
    if method == "delete":
        return client.delete(member_url(uuid4()), **headers)
    return getattr(client, method)(URL, INVITE, format="json", **headers)
