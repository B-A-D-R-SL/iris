# AI contribution: 50% or more AI-generated
"""Public role groups and account permission checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING
from uuid import UUID

from django.utils import timezone

from modules.accounts.roles import UserRole

if TYPE_CHECKING:
    from modules.accounts.models import Invitation, User

# Other modules may not import accounts.roles (import-linter), so they read
# UserRole and these groups from here.
STORE_ROLES = (UserRole.STORE_STAFF, UserRole.STORE_MANAGER)
STAFF_ROLES = (UserRole.INTAKE_WORKER, UserRole.ADMIN)
BENEFICIARY_ROLE = UserRole.BENEFICIARY


def is_admin(user: object) -> bool:
    """Return whether the user is an active authenticated administrator."""
    return bool(
        getattr(user, "is_authenticated", False)
        and getattr(user, "is_active", False)
        and getattr(user, "role", None) == UserRole.ADMIN
    )


def is_intake_staff(user: object) -> bool:
    """Return whether the user is an active intake worker or administrator."""
    return bool(
        getattr(user, "is_authenticated", False)
        and getattr(user, "is_active", False)
        and getattr(user, "role", None) in STAFF_ROLES
    )


def is_beneficiary(user: object) -> bool:
    """Return whether the user is an active authenticated beneficiary."""
    return bool(
        getattr(user, "is_authenticated", False)
        and getattr(user, "is_active", False)
        and getattr(user, "role", None) == BENEFICIARY_ROLE
    )


def store_manager_assignment(account_id: UUID, *, lock: bool = False) -> UUID | None:
    """Read the active manager's current store; lock its account through a save."""
    from modules.accounts.models import User

    users = User.objects.select_for_update() if lock else User.objects.all()
    account = (
        users.filter(pk=account_id, is_active=True, role=UserRole.STORE_MANAGER)
        .only("store_id")
        .first()
    )
    return account.store_id if account else None


@dataclass(frozen=True)
class AccountSummary:
    """What households may know about the account that uses a file's email."""

    id: UUID
    first_name: str
    last_name: str
    role: str
    is_active: bool
    preferred_language: str
    # US-02: whether someone proved they own the email (allauth's verified address).
    email_confirmed: bool
    store_team_removed: bool = False


def account_for_email(email: str, *, lock: bool = False) -> AccountSummary | None:
    """The account using this email (case-insensitive), or None (US-93).

    With `lock`, the row stays locked until the caller's transaction ends, so
    the role and activation a caller checks cannot change before it commits.
    """
    from allauth.account.models import EmailAddress
    from django.db.models import Exists, OuterRef, Q

    from modules.accounts.models import User

    users = User.objects.select_for_update() if lock else User.objects
    confirmed = EmailAddress.objects.filter(
        user_id=OuterRef("pk"), email__iexact=OuterRef("email"), verified=True
    )
    row = (
        users.filter(email__iexact=email)
        .annotate(
            email_confirmed=Exists(confirmed),
            store_team_removed=Q(store_team_removed_at__isnull=False),
        )
        .values(
            "id",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "preferred_language",
            "email_confirmed",
            "store_team_removed",
        )
        .first()
    )
    return AccountSummary(**row) if row else None


def email_confirmed_for_update(user_id: UUID) -> bool:
    """Lock the account's sign-in address, then say whether it is confirmed (US-02).

    The same test as `account_for_email`: a verified extra address does not
    count. Confirming saves only the address row, which locking the user does
    not cover. Reading under this lock counts a confirmation that commits first.
    """
    from allauth.account.models import EmailAddress

    from modules.accounts.models import User

    email = User.objects.values_list("email", flat=True).get(pk=user_id)
    addresses = EmailAddress.objects.select_for_update().filter(
        user_id=user_id, email__iexact=email
    )
    return any(addresses.values_list("verified", flat=True))


def removed_store_staff(
    email: str, store_id: UUID, *, lock: bool = False
) -> User | None:
    """Find the staff account explicitly removed by its own store team."""
    from modules.accounts.models import User

    users = User.objects.select_for_update(no_key=True) if lock else User.objects
    return users.filter(
        email__iexact=email,
        store_id=store_id,
        role=UserRole.STORE_STAFF,
        is_active=False,
        is_staff=False,
        is_superuser=False,
        store_team_removed_at__isnull=False,
    ).first()


def restoration_recipient(invitation: Invitation, *, lock: bool = False) -> User | None:
    """Check that the link still names the same inactive staff account and removal."""
    if (
        invitation.restoration_user_id is None
        or invitation.store_id is None
        or invitation.role != UserRole.STORE_STAFF
        or invitation.household_id is not None
    ):
        return None
    recipient = removed_store_staff(invitation.email, invitation.store_id, lock=lock)
    if (
        recipient is not None
        and recipient.pk == invitation.restoration_user_id
        and recipient.store_team_removed_at == invitation.restoration_removed_at
    ):
        return recipient
    return None


def invitation_is_usable(token: str, email: str) -> bool:
    """Check a queued link's recipient and current validity without exposing it.

    This is a preflight check, not a reservation: acceptance or reissue can still
    race a transport call already in progress. Accounts enforces validity again
    when the recipient attempts to accept the invitation.
    """
    from modules.accounts.models import Invitation

    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return False
    invitation = Invitation.objects.filter(
        token_hash=sha256(token.encode("utf-8")).hexdigest(),
        email__iexact=email,
        expires_at__gt=timezone.now(),
        accepted_at__isnull=True,
    ).first()
    if invitation is None:
        return False
    account = account_for_email(email)
    if invitation.restoration_user_id is not None:
        return bool(
            account is not None
            and account.id == invitation.restoration_user_id
            and account.email_confirmed
            and restoration_recipient(invitation) is not None
        )
    # US-02: an online sign-up nobody confirmed gives way when the link is accepted.
    return account is None or (
        not account.email_confirmed and not account.store_team_removed
    )
