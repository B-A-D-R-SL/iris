# AI contribution: 50% or more AI-generated
"""US-06: managers invite colleagues and remove staff from their own store."""

import logging
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import QuerySet, Value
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
DELIVERY_STATES = ("pending", "sent", "failed", "unknown")
INITIAL_DELIVERY_STATES = ("pending", "failed")
InitialDelivery = Literal["pending", "failed"]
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


def _locked_scope(manager: Any, expected_store_id: UUID | None) -> tuple[User, Any]:
    account, store_id = _manager(manager, lock=True)
    _check_store(store_id, expected_store_id)
    store = store_queries.for_team_management(store_id)
    if store is None:
        raise User.DoesNotExist
    return account, store


def _check_store(store_id: UUID, expected_store_id: UUID | None) -> None:
    if expected_store_id is not None and expected_store_id != store_id:
        raise StoreTeamChanged


def _live_invitations(store_id: UUID, now: datetime) -> QuerySet[Invitation]:
    return Invitation.objects.filter(
        store_id=store_id,
        role__in=TEAM_ROLES,
        accepted_at__isnull=True,
        expires_at__gt=now,
        store_slot_released_at__isnull=True,
    )


def _team_invitations(store_id: UUID, now: datetime) -> QuerySet[Invitation]:
    """Team issuance links its delivery. US-13 links are operator-managed."""
    return _live_invitations(store_id, now).filter(delivery_log_id__isnull=False)


def _pending_invitations(store_id: UUID, default_language: str) -> list[dict[str, Any]]:
    invitations = list(
        _team_invitations(store_id, timezone.now()).order_by("expires_at", "id")
    )
    delivery_details = notification_services.delivery_details(
        invitation.delivery_log_id
        for invitation in invitations
        if invitation.delivery_log_id is not None
    )
    pending = []
    for invitation in invitations:
        delivery_id = invitation.delivery_log_id
        details = delivery_details.get(delivery_id) if delivery_id is not None else None
        delivery, language = details or ("unknown", default_language)
        pending.append(
            {
                "id": invitation.pk,
                "first_name": invitation.first_name,
                "last_name": invitation.last_name,
                "email": invitation.email,
                "role": invitation.role,
                "expires_at": invitation.expires_at,
                "delivery": delivery,
                "language": language,
            }
        )
    return pending


def get_store_team(
    manager: Any, *, expected_store_id: UUID | None = None
) -> dict[str, Any]:
    """List active colleagues in a stable order; managers are never removable."""
    account, store_id = _manager(manager)
    _check_store(store_id, expected_store_id)
    members = (
        User.objects.filter(store_id=store_id, is_active=True, role__in=TEAM_ROLES)
        .order_by("last_name", "first_name", "id")
        .values("id", "first_name", "last_name", "email", "role")
    )
    return {
        "store_id": store_id,
        "invitable_roles": TEAM_ROLES,
        "pending_invitations": _pending_invitations(
            store_id, account.preferred_language
        ),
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


def _notify(email: str, token: str, language: str) -> tuple[UUID, InitialDelivery]:
    origin = getattr(settings, "PUBLIC_APP_ORIGIN", None)
    url = (
        f"{origin.rstrip('/')}/invitation/{token}" if isinstance(origin, str) else None
    )
    delivery = notification_services.send(
        email, "invitation", {"language": language, "invitation_url": url}
    )
    invitation_id = services.record_invitation_delivery(token, delivery.pk)
    # A pending delivery is scheduled after commit, so it is not yet confirmed sent.
    return invitation_id, "failed" if delivery.status == "failed" else "pending"


def _expire_invitation(invitation: Invitation, now: datetime) -> None:
    invitation.expires_at = now
    invitation.store_slot_released_at = now
    invitation.save(update_fields=["expires_at", "store_slot_released_at"])


def _expire_failed_invitation(store_id: UUID, email: str) -> None:
    now = timezone.now()
    pending = (
        _live_invitations(store_id, now)
        .select_for_update()
        .alias(normalized_email=Lower("email"))
        .filter(normalized_email=Lower(Value(email)))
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
    _expire_invitation(pending, now)


def _issue_invitation(
    account: User, store: Any, identity: dict[str, str], language: str
) -> InitialDelivery:
    token = services.create_store_team_invitation(
        first_name=identity["first_name"],
        last_name=identity["last_name"],
        email=identity["email"],
        role=identity["role"],
        store=store,
        invited_by=account,
    )
    invitation_id, delivery = _notify(identity["email"], token, language)
    audit_services.record(
        account, "invite", "invitation", invitation_id, {"role": identity["role"]}
    )
    return delivery


@transaction.atomic
def invite_store_team_member(
    *,
    manager: Any,
    first_name: str,
    last_name: str,
    email: str,
    role: str,
    language: str | None = None,
    expected_store_id: UUID | None = None,
) -> InitialDelivery:
    """Authorize and serialize issuance; raw tokens stay in queued email context."""
    account, store = _locked_scope(manager, expected_store_id)
    identity = _invitation_identity(first_name, last_name, email, role)
    if language is not None and language not in services.LANGUAGES:
        raise ValidationError({"language": services.INVALID_LANGUAGE})
    _expire_failed_invitation(store.pk, identity["email"])
    return _issue_invitation(
        account, store, identity, language or account.preferred_language
    )


@transaction.atomic
def resend_store_team_invitation(
    *, manager: Any, invitation_id: UUID, expected_store_id: UUID | None = None
) -> InitialDelivery:
    """Replace a live link while preserving its original recipient, role and language."""
    account, store = _locked_scope(manager, expected_store_id)
    now = timezone.now()
    invitation = (
        _team_invitations(store.pk, now).select_for_update().get(pk=invitation_id)
    )
    identity = {
        "first_name": invitation.first_name,
        "last_name": invitation.last_name,
        "email": invitation.email,
        "role": invitation.role,
    }
    delivery_id = invitation.delivery_log_id
    language = account.preferred_language
    if delivery_id is not None:
        details = notification_services.delivery_details([delivery_id]).get(delivery_id)
        if details is not None:
            _, language = details
    _expire_invitation(invitation, now)
    return _issue_invitation(account, store, identity, language)


@transaction.atomic
def cancel_store_team_invitation(
    *, manager: Any, invitation_id: UUID, expected_store_id: UUID | None = None
) -> None:
    """Expire only a still-pending invitation issued by the store's team."""
    account, store = _locked_scope(manager, expected_store_id)
    now = timezone.now()
    invitation = (
        _team_invitations(store.pk, now).select_for_update().get(pk=invitation_id)
    )
    _expire_invitation(invitation, now)
    audit_services.record(
        account,
        "update",
        "invitation",
        invitation.pk,
        {"operation": "cancel", "role": invitation.role},
    )
    transaction.on_commit(
        lambda: logger.info(
            "store_team_invitation_cancelled",
            extra={"event": "store_team_invitation_cancelled"},
        )
    )


@transaction.atomic
def remove_store_team_member(
    *,
    manager: Any,
    member_id: UUID,
    expected_store_id: UUID | None = None,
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
        member.store_team_removed_at = timezone.now()
        member.save(update_fields=["is_active", "store_team_removed_at", "updated_at"])
        audit_services.record(account, "deactivate", "user", member.pk, {})
        transaction.on_commit(
            lambda: logger.info(
                "store_team_member_removed",
                extra={"event": "store_team_member_removed"},
            )
        )
