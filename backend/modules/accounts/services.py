# AI contribution: 50% or more AI-generated
"""Public account invitation operations with atomic, single-use acceptance."""

import logging
import re
import secrets
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import NON_FIELD_ERRORS, PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Q, Value
from django.db.models.functions import Lower
from django.dispatch import Signal
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from modules.accounts import queries
from modules.accounts.models import (
    PENDING_STORE_INVITATION_CODE,
    PENDING_STORE_INVITATION_CONSTRAINT,
    PENDING_STORE_INVITATION_MESSAGE,
    Invitation,
    User,
)
from modules.accounts.roles import UserRole
from modules.audit import services as audit_services
from modules.rules import queries as rule_queries

logger = logging.getLogger("iris.accounts")

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
_EMAIL_UNIQUE_CONSTRAINTS = frozenset(
    ("accounts_user_email_key", "accounts_user_email_ci_unique")
)

# US-93: sent inside the acceptance transaction with `user` and `household_id`
# when the invitation names a household. Households links the account; a
# receiver that raises rolls the whole acceptance back. Accounts never imports
# households (import-linter), so the link travels through this signal.
invitation_accepted = Signal()

# US-08: sent inside the caller's transaction with `user` and `language` after a
# user's language is saved. Households keeps the holder's file in the same
# language, so the household's emails follow the account too.
language_changed = Signal()

# US-08: the account's language field is the one list of languages. The API and
# this service both read it, and both refuse any other value with this message.
LANGUAGE_CHOICES = User._meta.get_field("preferred_language").choices or ()
LANGUAGES = frozenset(str(code) for code, _label in LANGUAGE_CHOICES)
INVALID_LANGUAGE = _("Choose French or English.")


def _identity_text(value: str, field: str) -> str:
    """Keep service inputs predictable before Django validates model fields."""
    if not isinstance(value, str):
        raise ValidationError({field: _("Enter a valid value.")})
    return value.strip()


def trust_email(user: User) -> None:
    """Confirm the email of an account a trusted command made (US-02)."""
    User.objects.trust_email(user)


def _email_registered() -> ValidationError:
    return ValidationError(
        _("An account already uses this email address."),
        code="email_already_registered",
    )


def _require_new_email(email: str) -> None:
    """A new-account invitation cannot claim a confirmed or removed account.

    An online sign-up nobody confirmed does not hold its email yet (US-02).
    """
    account = queries.account_for_email(email)
    if account is not None and (account.email_confirmed or account.store_team_removed):
        raise _email_registered()


def _replace_unconfirmed_account(email: str) -> None:
    """The invitation link proves the email, so an unconfirmed sign-up gives way."""
    account = queries.account_for_email(email, lock=True)
    if account is None:
        return
    if account.store_team_removed or queries.email_confirmed_for_update(account.id):
        raise _email_registered()
    try:
        with transaction.atomic():
            User.objects.filter(pk=account.id).delete()
    except ProtectedError as exc:
        raise _email_registered() from exc
    transaction.on_commit(
        lambda: logger.info(
            "unconfirmed_account_replaced",
            extra={"event": "unconfirmed_account_replaced"},
        )
    )


def _invitation_expiry(now: datetime) -> datetime:
    """Resolve the active lifetime without inventing a fallback configuration."""
    rule = rule_queries.active("invitations", at=now)
    days = (
        rule.values.get("expires_after_days")
        if rule and isinstance(rule.values, dict)
        else None
    )
    if type(days) is not int or days < 1:
        raise ValidationError(
            _("Invitations are temporarily unavailable. Try again later."),
            code="invitation_unavailable",
        )
    try:
        return now + timedelta(days=days)
    except OverflowError as exc:
        raise ValidationError(
            _("Invitations are temporarily unavailable. Try again later."),
            code="invitation_unavailable",
        ) from exc


class StoreInvitationPending(ValidationError):
    def __init__(self) -> None:
        super().__init__(
            PENDING_STORE_INVITATION_MESSAGE, code=PENDING_STORE_INVITATION_CODE
        )


def _release_expired_store_slot(store_id: UUID, email: str, now: datetime) -> None:
    Invitation.objects.alias(email_key=Lower("email")).filter(
        store_id=store_id,
        email_key=Lower(Value(email)),
        accepted_at__isnull=True,
        store_slot_released_at__isnull=True,
        expires_at__lte=now,
    ).update(store_slot_released_at=now)


def _save_invitation(invitation: Invitation) -> None:
    try:
        invitation.full_clean()
        invitation.save()
    except ValidationError as exc:
        errors = getattr(exc, "error_dict", {}).get(NON_FIELD_ERRORS, ())
        if any(error.code == PENDING_STORE_INVITATION_CODE for error in errors):
            raise StoreInvitationPending from exc
        raise
    except IntegrityError as exc:
        diagnostic = getattr(exc.__cause__, "diag", None)
        if (
            getattr(diagnostic, "constraint_name", None)
            == PENDING_STORE_INVITATION_CONSTRAINT
        ):
            raise StoreInvitationPending from exc
        raise


def _issue_invitation(
    *,
    email: str,
    first_name: str,
    last_name: str,
    role: str,
    store: Any = None,
    invited_by: User | None = None,
    household_id: UUID | None = None,
    restoration: User | None = None,
) -> str:
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    invitation = Invitation(
        email=email,
        first_name=_identity_text(first_name, "first_name"),
        last_name=_identity_text(last_name, "last_name"),
        role=role,
        store=store,
        invited_by=invited_by,
        household_id=household_id,
        token_hash=sha256(token.encode("utf-8")).hexdigest(),
        expires_at=_invitation_expiry(now),
        restoration_user_id=restoration.pk if restoration else None,
        restoration_removed_at=restoration.store_team_removed_at
        if restoration
        else None,
    )
    if invitation.store_id is not None:
        _release_expired_store_slot(invitation.store_id, email, now)
    _save_invitation(invitation)
    transaction.on_commit(
        lambda: logger.info("invitation_created", extra={"event": "invitation_created"})
    )
    return token


def _normalize_invitation_email(email: str) -> str:
    return User.objects.normalize_email(_identity_text(email, "email")).lower()


@transaction.atomic
def create_invitation(
    email: str,
    first_name: str,
    last_name: str,
    role: str,
    store: Any = None,
    invited_by: User | None = None,
    household_id: UUID | None = None,
) -> str:
    """Save a new account assignment and return its token to the caller.

    `household_id` names the walk-in file the accepted account will hold (US-93).
    """
    email = _normalize_invitation_email(email)
    _require_new_email(email)
    return _issue_invitation(
        email=email,
        first_name=first_name,
        last_name=last_name,
        role=role,
        store=store,
        invited_by=invited_by,
        household_id=household_id,
    )


@transaction.atomic
def create_store_team_invitation(
    *,
    email: str,
    first_name: str,
    last_name: str,
    role: str,
    store: Any,
    invited_by: User,
) -> str:
    """Issue a new team assignment or restore an exact same-store staff account."""
    store_id = getattr(store, "pk", None)
    if (
        not isinstance(store_id, UUID)
        or queries.store_manager_assignment(invited_by.pk, lock=True) != store_id
    ):
        raise PermissionDenied(_("Only a store manager can manage their store team."))
    if role not in queries.STORE_ROLES:
        raise ValidationError(_("Choose store staff or store manager."))
    email = _normalize_invitation_email(email)
    restoration = (
        queries.removed_store_staff(email, store_id, lock=True)
        if role == UserRole.STORE_STAFF
        else None
    )
    if restoration is None:
        _require_new_email(email)
    elif not queries.email_confirmed_for_update(restoration.pk):
        raise _email_registered()
    if restoration is not None:
        first_name = restoration.first_name or first_name
        last_name = restoration.last_name or last_name
    return _issue_invitation(
        email=email,
        first_name=first_name,
        last_name=last_name,
        role=role,
        store=store,
        invited_by=invited_by,
        restoration=restoration,
    )


def record_invitation_delivery(token: str, email_log_id: UUID) -> UUID:
    """Associate the queued message with its exact issued link, without saving the token."""
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    invitation = Invitation.objects.only("id").get(token_hash=token_hash)
    invitation.delivery_log_id = email_log_id
    invitation.save(update_fields=["delivery_log_id"])
    return invitation.pk


@transaction.atomic
def reissue_store_manager_invitation(
    *, email: str, first_name: str, last_name: str, store: Any, invited_by: User
) -> str:
    """Expire previous links under lock, then issue a fresh manager invitation.

    The calling stores service locks the application to serialize reissues.
    Locking invitations also serializes against concurrent acceptance. A failed
    issuance rolls back expiry changes, preserving the previous usable link.
    """
    if not invited_by.is_active or invited_by.role != UserRole.ADMIN:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied(_("An active admin is required."))
    previous = list(
        Invitation.objects.select_for_update().filter(
            store=store, email__iexact=email, role=UserRole.STORE_MANAGER
        )
    )
    if not previous or any(item.accepted_at is not None for item in previous):
        raise ValidationError(
            _("No unaccepted store-manager invitation exists."),
            code="invitation_not_pending",
        )
    now = timezone.now()
    Invitation.objects.filter(
        pk__in=[item.pk for item in previous], expires_at__gt=now
    ).update(expires_at=now)
    return create_invitation(
        email, first_name, last_name, UserRole.STORE_MANAGER, store, invited_by
    )


def lock_household_invitations(household_id: UUID) -> None:
    """Lock a household's unaccepted invitations for the caller's transaction.

    Acceptance locks the invitation, then the household (US-93). A caller about
    to lock the household and then expire its links calls this first, so both
    take the same order and wait for each other instead of deadlocking.
    """
    list(
        Invitation.objects.select_for_update()
        .filter(household_id=household_id, accepted_at__isnull=True)
        .values_list("pk", flat=True)
    )


@transaction.atomic
def reissue_household_invitation(
    *,
    household_id: UUID,
    email: str,
    first_name: str,
    last_name: str,
    invited_by: User,
) -> str:
    """Expire a walk-in household's earlier links, then issue a fresh one (US-93).

    Also expires unaccepted beneficiary links for the same email that name no
    household: they were sent before invitations named their household. Raises
    email_already_registered when the email now has an account; the earlier
    links then stay usable because the transaction rolls back.
    """
    if not queries.is_intake_staff(invited_by):
        raise PermissionDenied(_("Only active intake workers and admins can invite."))
    now = timezone.now()
    # The caller locks the household's links first (lock_household_invitations).
    Invitation.objects.filter(
        Q(household_id=household_id)
        | Q(household__isnull=True, email__iexact=email, role=UserRole.BENEFICIARY),
        accepted_at__isnull=True,
        expires_at__gt=now,
    ).update(expires_at=now)
    return create_invitation(
        email,
        first_name,
        last_name,
        UserRole.BENEFICIARY,
        invited_by=invited_by,
        household_id=household_id,
    )


def _locked_invitation(token: str) -> Invitation:
    """Resolve only correctly shaped URL-safe tokens while holding the row lock."""
    if not isinstance(token, str) or not _TOKEN_PATTERN.fullmatch(token):
        raise ValidationError(
            _("This invitation link is invalid."), code="invitation_invalid"
        )
    token_hash = sha256(token.encode("utf-8")).hexdigest()
    invitation = (
        Invitation.objects.select_for_update().filter(token_hash=token_hash).first()
    )
    if invitation is None:
        raise ValidationError(
            _("This invitation link is invalid."), code="invitation_invalid"
        )
    return invitation


def _validate_invitation_password(password: str, user: User) -> None:
    if not isinstance(password, str) or not password.strip():
        raise ValidationError(
            {"password": ValidationError(_("Enter a password."), code="required")}
        )
    try:
        validate_password(password, user=user)
    except ValidationError as exc:
        raise ValidationError({"password": exc.error_list}) from exc


def _create_invited_user(invitation: Invitation, password: str) -> User:
    """Validate against recipient attributes, then rely on database email uniqueness."""
    values: dict[str, Any] = {
        "email": invitation.email,
        "first_name": invitation.first_name,
        "last_name": invitation.last_name,
        "role": invitation.role,
        "store_id": invitation.store_id,
        "is_active": True,
    }
    _validate_invitation_password(password, User(**values))
    try:
        with transaction.atomic():
            return User.objects.create_user(password=password, **values)
    except IntegrityError as exc:
        diagnostic = getattr(exc.__cause__, "diag", None)
        if (
            getattr(diagnostic, "constraint_name", None)
            not in _EMAIL_UNIQUE_CONSTRAINTS
        ):
            raise
        raise _email_registered() from exc


def _restore_invited_user(invitation: Invitation, password: str) -> User:
    recipient = queries.restoration_recipient(invitation, lock=True)
    if recipient is None or not queries.email_confirmed_for_update(recipient.pk):
        raise ValidationError(
            _("This invitation link is invalid."), code="invitation_invalid"
        )
    _validate_invitation_password(password, recipient)
    recipient.set_password(password)
    recipient.is_active = True
    recipient.store_team_removed_at = None
    recipient.save(
        update_fields=["password", "is_active", "store_team_removed_at", "updated_at"]
    )
    audit_services.record(recipient, "reactivate", "user", recipient.pk, {})
    return recipient


@transaction.atomic
def accept_invitation(token: str, password: str) -> User:
    """Create or restore the assigned account and consume the token atomically."""
    invitation = _locked_invitation(token)
    if invitation.accepted_at is not None:
        raise ValidationError(
            _("This invitation link has already been used."), code="invitation_used"
        )
    now = timezone.now()
    if invitation.expires_at <= now:
        raise ValidationError(
            _("This invitation link has expired."), code="invitation_expired"
        )
    if invitation.restoration_user_id is not None:
        user = _restore_invited_user(invitation, password)
    else:
        _replace_unconfirmed_account(invitation.email)
        user = _create_invited_user(invitation, password)
    invitation.accepted_at = now
    invitation.save(update_fields=["accepted_at"])
    if invitation.household_id is not None:
        invitation_accepted.send(
            sender=Invitation, user=user, household_id=invitation.household_id
        )
    transaction.on_commit(
        lambda: logger.info(
            "invitation_accepted", extra={"event": "invitation_accepted"}
        )
    )
    return user


@transaction.atomic
def change_language(user: User, language: str) -> User:
    """Save the user's interface and email language (US-08).

    Every later email to the user, and to the household file they hold, uses it.
    `language_changed` is sent even when the value is unchanged, so a household
    file that drifted (for example linked at the counter) is brought back in step.
    The row is locked and its language read again first: the caller's instance
    may be stale if another request changed the language since it was loaded.
    The caller's instance is updated in place, so it matches the saved account.
    """
    if language not in LANGUAGES:
        raise ValidationError(INVALID_LANGUAGE, code="invalid_language")
    user.preferred_language = (
        User.objects.select_for_update()
        .values_list("preferred_language", flat=True)
        .get(pk=user.pk)
    )
    if user.preferred_language != language:
        user.preferred_language = language
        user.save(update_fields=["preferred_language", "updated_at"])
        # Only a real change is logged; an unchanged choice (or a new walk-in
        # account already in its file's language) writes no log line.
        transaction.on_commit(
            lambda: logger.info("language_changed", extra={"event": "language_changed"})
        )
    language_changed.send(sender=User, user=user, language=language)
    return user
