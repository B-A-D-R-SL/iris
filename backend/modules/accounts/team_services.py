# AI contribution: 50% or more AI-generated
"""US-06: managers invite colleagues and remove staff from their own store."""

import logging
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Value
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from modules.accounts import services
from modules.accounts.models import Invitation, User
from modules.accounts.roles import UserRole
from modules.audit import services as audit_services
from modules.notifications import services as notification_services
from modules.stores import queries as store_queries

TEAM_ROLES = (UserRole.STORE_STAFF, UserRole.STORE_MANAGER)
MANAGER_REQUIRED = _("Only a store manager can manage their store team.")
logger = logging.getLogger("iris.accounts")


class StoreTeamChanged(Exception):
    """The manager's current assignment differs from the displayed team."""


class MemberNotRemovable(PermissionDenied):
    """Managers may remove store staff, but cannot remove managers."""


def can_manage_store_team(user: Any) -> bool:
    return bool(
        user.is_authenticated
        and user.is_active
        and getattr(user, "role", None) == UserRole.STORE_MANAGER
        and isinstance(getattr(user, "store_id", None), UUID)
    )


def _manager(manager: Any, *, lock: bool = False) -> tuple[User, UUID]:
    account_id = getattr(manager, "pk", None)
    if not getattr(manager, "is_authenticated", False) or not isinstance(
        account_id, UUID
    ):
        raise PermissionDenied(MANAGER_REQUIRED)
    users = User.objects.select_for_update() if lock else User.objects.all()
    account = users.filter(
        pk=account_id,
        is_active=True,
        role=UserRole.STORE_MANAGER,
    ).first()
    if account is None or account.store_id is None:
        raise PermissionDenied(MANAGER_REQUIRED)
    return account, account.store_id


def _locked_scope(
    manager: Any, expected_store_id: UUID | str | None
) -> tuple[User, Any]:
    account, store_id = _manager(manager, lock=True)
    _check_store(store_id, expected_store_id)
    store = store_queries.for_team_management(store_id)
    if store is None:
        raise User.DoesNotExist
    return account, store


def _check_store(store_id: UUID, expected_store_id: UUID | str | None) -> None:
    if expected_store_id is not None and str(expected_store_id) != str(store_id):
        raise StoreTeamChanged


def get_store_team(
    manager: Any, *, expected_store_id: UUID | str | None = None
) -> dict[str, Any]:
    """List active colleagues in a stable order; managers are never removable."""
    _, store_id = _manager(manager)
    _check_store(store_id, expected_store_id)
    members = (
        User.objects.filter(store_id=store_id, is_active=True, role__in=TEAM_ROLES)
        .order_by("last_name", "first_name", "id")
        .values("id", "first_name", "last_name", "email", "role")
    )
    return {
        "store_id": store_id,
        "invitable_roles": TEAM_ROLES,
        "members": [
            {**member, "can_remove": member["role"] == UserRole.STORE_STAFF}
            for member in members
        ],
    }


def _identity(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError({field: _("This field is required.")})
    value = value.strip()
    if len(value) > maximum:
        raise ValidationError(
            {
                field: _(
                    "Ensure this field has no more than %(limit_value)s characters."
                )
                % {"limit_value": maximum}
            }
        )
    return value


def _invitation_identity(
    first_name: str, last_name: str, email: str, role: str
) -> dict[str, str]:
    first_name = _identity(first_name, "first_name", 100)
    last_name = _identity(last_name, "last_name", 100)
    email = _identity(email, "email", 254).lower()
    try:
        validate_email(email)
    except ValidationError as exc:
        raise ValidationError({"email": _("Enter a valid email address.")}) from exc
    if role not in TEAM_ROLES:
        raise ValidationError({"role": _("Choose store staff or store manager.")})
    return {
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "role": role,
    }


def _notify(email: str, token: str, language: str) -> None:
    origin = getattr(settings, "PUBLIC_APP_ORIGIN", None)
    url = (
        f"{origin.rstrip('/')}/invitation/{token}" if isinstance(origin, str) else None
    )
    delivery = notification_services.send(
        email, "invitation", {"language": language, "invitation_url": url}
    )
    services.record_invitation_delivery(token, delivery.pk)


def _expire_failed_invitation(store_id: UUID, email: str) -> None:
    now = timezone.now()
    pending = (
        Invitation.objects.select_for_update()
        .alias(normalized_email=Lower("email"))
        .filter(
            store_id=store_id,
            normalized_email=Lower(Value(email)),
            accepted_at__isnull=True,
            expires_at__gt=now,
            store_slot_released_at__isnull=True,
        )
        .first()
    )
    if pending is None:
        return
    if (
        pending.delivery_log_id is None
        or not notification_services.delivery_failed_before_transport(
            pending.delivery_log_id
        )
    ):
        raise services.StoreInvitationPending
    pending.expires_at = now
    pending.save(update_fields=["expires_at"])


@transaction.atomic
def invite_store_team_member(
    *,
    manager: Any,
    first_name: str,
    last_name: str,
    email: str,
    role: str,
    expected_store_id: UUID | str | None = None,
) -> None:
    """Authorize and serialize issuance; raw tokens stay in queued email context."""
    account, store = _locked_scope(manager, expected_store_id)
    identity = _invitation_identity(first_name, last_name, email, role)
    _expire_failed_invitation(store.pk, identity["email"])
    token = services.create_invitation(
        first_name=identity["first_name"],
        last_name=identity["last_name"],
        email=identity["email"],
        role=identity["role"],
        store=store,
        invited_by=account,
    )
    audit_services.record(account, "invite", "store", store.pk, {})
    _notify(identity["email"], token, account.preferred_language)


@transaction.atomic
def remove_store_team_member(
    *,
    manager: Any,
    member_id: UUID,
    expected_store_id: UUID | str | None = None,
) -> None:
    """Deactivate same-store staff without changing their role or historical links."""
    account, store = _locked_scope(manager, expected_store_id)
    members = User.objects.filter(pk=member_id, store_id=store.pk, role__in=TEAM_ROLES)
    role = members.values_list("role", flat=True).first()
    if role is None:
        raise User.DoesNotExist
    # A manager already locks their own row before the store. Never wait for
    # another manager's row while holding that store lock for a forbidden removal.
    if role != UserRole.STORE_STAFF:
        raise MemberNotRemovable(_("Only store staff can be removed from the team."))
    member = members.select_for_update().filter(role=UserRole.STORE_STAFF).first()
    if member is None:
        raise User.DoesNotExist
    if member.is_active:
        member.is_active = False
        member.save(update_fields=["is_active", "updated_at"])
        audit_services.record(account, "deactivate", "user", member.pk, {})
        transaction.on_commit(
            lambda: logger.info(
                "store_team_member_removed",
                extra={"event": "store_team_member_removed"},
            )
        )
