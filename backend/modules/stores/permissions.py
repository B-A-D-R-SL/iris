# AI contribution: 50% or more AI-generated
"""Ownership boundary for the manager's own store profile (US-15)."""

from typing import Any
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils.translation import gettext_lazy as _

from modules.accounts.queries import UserRole


def manager_store_id(manager: Any) -> UUID:
    """Require an active manager and a real assignment; store status is separate."""
    store_id = getattr(manager, "store_id", None)
    if (
        not getattr(manager, "is_authenticated", False)
        or not getattr(manager, "is_active", False)
        or getattr(manager, "role", None) != UserRole.STORE_MANAGER
        or not isinstance(store_id, UUID)
    ):
        raise PermissionDenied(
            _("Only a store manager can manage their store profile.")
        )
    return store_id
