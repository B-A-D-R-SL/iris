# AI contribution: 50% or more AI-generated
import uuid
from typing import Any, ClassVar

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from modules.accounts.queries import STORE_ROLES
from modules.accounts.roles import UserRole

PENDING_STORE_INVITATION_CONSTRAINT = "accounts_invitation_pending_store_email"
PENDING_STORE_INVITATION_CODE = "invitation_pending"
PENDING_STORE_INVITATION_MESSAGE = _(
    "An invitation for this email address is already pending for this store."
)


class UserManager(BaseUserManager["User"]):
    def get_by_natural_key(self, email: str | None) -> "User":
        return self.get(email__iexact=email)

    def create_user(
        self, email: str, password: str | None = None, **extra_fields: Any
    ) -> "User":
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        # Both or neither: a retry must not meet an account without its address.
        with transaction.atomic(using=self._db):
            user.save(using=self._db)
            # US-02: invitations, superusers and factories vouch for the email.
            self.trust_email(user)
        return user

    def trust_email(self, user: "User") -> None:
        """Confirm the email of an account whose creator vouches for it (US-02).

        Online signup never calls this, so its accounts must confirm their email.
        Only one row per email may be verified: as in migration 0007, the sign-in
        email is this account's, so another account's verified copy of it (an
        extra address) stays, unverified; that account keeps its own email.
        """
        from allauth.account.models import EmailAddress

        EmailAddress.objects.filter(email__iexact=user.email, verified=True).exclude(
            user=user
        ).update(verified=False)
        addresses = EmailAddress.objects.filter(user=user)
        if addresses.filter(email__iexact=user.email).update(verified=True):
            return
        EmailAddress.objects.create(
            user=user,
            email=user.email.lower(),
            primary=not addresses.filter(primary=True).exists(),
            verified=True,
        )

    def create_superuser(
        self, email: str, password: str | None = None, **extra_fields: Any
    ) -> "User":
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", UserRole.ADMIN)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Superusers must have is_staff and is_superuser enabled")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None  # type: ignore[assignment]
    date_joined = None  # type: ignore[assignment]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=16, blank=True)
    preferred_language = models.CharField(
        max_length=2, choices=[("fr", "Français"), ("en", "English")], default="fr"
    )
    role = models.CharField(
        max_length=20, choices=UserRole.choices, default=UserRole.BENEFICIARY
    )
    store = models.ForeignKey(
        "stores.Store", null=True, blank=True, on_delete=models.PROTECT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    store_team_removed_at = models.DateTimeField(null=True, blank=True)
    # US-02: when an online applicant accepted the terms and privacy policy.
    terms_accepted_at = models.DateTimeField(
        _("Terms accepted at"), null=True, blank=True
    )

    objects: ClassVar[UserManager] = UserManager()  # type: ignore[assignment]
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        constraints = [  # noqa: RUF012 - Django model metadata.
            models.UniqueConstraint(
                Lower("email"), name="accounts_user_email_ci_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(store__isnull=False)
                | ~models.Q(role__in=list(STORE_ROLES)),
                name="accounts_user_store_required_for_store_roles",
            ),
        ]


class Invitation(models.Model):
    """A single-use link with a fixed new account assignment or restoration."""

    id = models.UUIDField(_("ID"), primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(_("Email address"))
    first_name = models.CharField(_("First name"), max_length=150)
    last_name = models.CharField(_("Last name"), max_length=150)
    role = models.CharField(_("Role"), max_length=20, choices=UserRole.choices)
    store = models.ForeignKey(
        "stores.Store",
        verbose_name=_("Store"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="account_invitations",
    )
    # US-93: the walk-in file whose holder the accepted account becomes. No
    # reverse accessor: households reads invitations only through accounts.
    household = models.ForeignKey(
        "households.Household",
        verbose_name=_("Household"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    token_hash = models.CharField(_("Token hash"), max_length=64, unique=True)
    expires_at = models.DateTimeField(_("Expires at"))
    accepted_at = models.DateTimeField(_("Accepted at"), null=True, blank=True)
    # Expired rows release their reservation when the same store and email are issued again.
    store_slot_released_at = models.DateTimeField(null=True, blank=True)
    # Tie restoration to one account and one removal, even if that account is later deleted.
    restoration_user_id = models.UUIDField(null=True, blank=True)
    restoration_removed_at = models.DateTimeField(null=True, blank=True)
    # Notifications owns the delivery record and exposes status by identifier.
    delivery_log_id = models.UUIDField(null=True, blank=True)
    invited_by = models.ForeignKey(
        "accounts.User",
        verbose_name=_("Invited by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="issued_invitations",
    )

    class Meta:
        verbose_name = _("Invitation")
        verbose_name_plural = _("Invitations")
        constraints = [  # noqa: RUF012 - Django model metadata.
            models.CheckConstraint(
                condition=models.Q(store__isnull=False)
                | ~models.Q(role__in=list(STORE_ROLES)),
                name="accounts_invitation_store_required_for_store_roles",
            ),
            models.CheckConstraint(
                condition=models.Q(store_slot_released_at__isnull=True)
                | models.Q(expires_at__lte=models.F("store_slot_released_at")),
                name="accounts_invitation_release_after_expiry",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    restoration_user_id__isnull=True,
                    restoration_removed_at__isnull=True,
                )
                | models.Q(
                    restoration_user_id__isnull=False,
                    restoration_removed_at__isnull=False,
                    store__isnull=False,
                    household__isnull=True,
                    role=UserRole.STORE_STAFF,
                ),
                name="accounts_invitation_valid_team_restoration",
            ),
            models.UniqueConstraint(
                models.F("store"),
                Lower("email"),
                condition=models.Q(
                    store__isnull=False,
                    accepted_at__isnull=True,
                    store_slot_released_at__isnull=True,
                ),
                name=PENDING_STORE_INVITATION_CONSTRAINT,
                violation_error_code=PENDING_STORE_INVITATION_CODE,
                violation_error_message=PENDING_STORE_INVITATION_MESSAGE,
            ),
        ]
