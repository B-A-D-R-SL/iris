# AI contribution: 50% or more AI-generated
"""The fields online signup adds to allauth's signup form (US-02)."""

import logging
from typing import Any

from django import forms
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from modules.accounts.models import User

logger = logging.getLogger("iris.auth")
LANGUAGES = [("fr", "Français"), ("en", "English")]


class SignupForm(forms.Form):
    """allauth builds its headless signup input on this form (ACCOUNT_SIGNUP_FORM_CLASS).

    Fields it does not declare, such as a role, store or household, are ignored.
    """

    preferred_language = forms.ChoiceField(choices=LANGUAGES, required=False)
    accept_terms = forms.BooleanField(required=False)

    def clean_preferred_language(self) -> str:
        """French unless the applicant chose English."""
        return self.cleaned_data["preferred_language"] or "fr"

    def clean_accept_terms(self) -> bool:
        if not self.cleaned_data["accept_terms"]:
            raise ValidationError(
                _("Accept the terms of use and the privacy policy."),
                code="terms_required",
            )
        return True

    def clean(self) -> dict[str, Any]:
        """Check the password against the email too.

        allauth's headless signup validates the password without a user, so
        Django's similarity validator would never see the email.
        """
        cleaned: dict[str, Any] = super().clean() or {}
        email, password = cleaned.get("email"), cleaned.get("password")
        if email and password and "password" not in self.errors:
            try:
                validate_password(password, User(email=email))
            except ValidationError as error:
                self.add_error("password", error)
        # allauth's clean_email has run. A valid sign-up with an existing email skips
        # the hashing a new account pays for, so pay it here: the response time must
        # not tell them apart. A refused form saves nothing either way, so it skips it.
        # Nothing after this clean() adds errors: allauth only checks email2 and phone.
        if (
            password
            and not self.errors
            and getattr(self, "account_already_exists", False)
        ):
            make_password(password)
        return cleaned

    def signup(self, request: HttpRequest, user: User) -> None:
        """Save the language and the time the terms were accepted."""
        user.preferred_language = self.cleaned_data["preferred_language"]
        user.terms_accepted_at = timezone.now()
        user.save(update_fields=["preferred_language", "terms_accepted_at"])
        user_id = user.pk
        transaction.on_commit(
            lambda: logger.info(
                "Signup completed",
                extra={"event": "signup_completed", "user_id": user_id},
            )
        )
