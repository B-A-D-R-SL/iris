# AI contribution: 50% or more AI-generated
"""Read-only access to versioned business-rule settings."""

from datetime import datetime
from typing import TypedDict

from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from django.utils import timezone

from modules.rules.domain.schemas import RuleValidationError, validate_rule_values
from modules.rules.models import RuleSetVersion


class NotificationPolicy(TypedDict):
    retry_delays_seconds: list[int]
    job_retention_hours: int


def _rule_versions(rule_type: str, at: datetime) -> QuerySet[RuleSetVersion]:
    if not isinstance(rule_type, str) or not (
        normalized_rule_type := rule_type.strip()
    ):
        raise ValidationError("rule_type must be a non-empty string.")
    if timezone.is_naive(at):
        raise ValidationError("at must be timezone-aware.")
    return RuleSetVersion.objects.filter(rule_type=normalized_rule_type)


def active(rule_type: str, at: datetime | None = None) -> RuleSetVersion | None:
    """Return the rule version in effect for ``rule_type`` at ``at``.

    A later version number does not necessarily have a later effective date.
    Ordering by effective time first therefore keeps historical lookups correct
    when a correction is published with a backdated effective date.
    """
    effective_at = timezone.now() if at is None else at
    return (
        _rule_versions(rule_type, effective_at)
        .filter(effective_from__lte=effective_at)
        .order_by("-effective_from", "-version")
        .first()
    )


def next_effective_from(rule_type: str, *, at: datetime) -> datetime | None:
    """Return the first scheduled activation strictly after ``at``."""
    return (
        _rule_versions(rule_type, at)
        .filter(effective_from__gt=at)
        .order_by("effective_from")
        .values_list("effective_from", flat=True)
        .first()
    )


def household_suspension_reason_max_length() -> int:
    """Return the active limit or fail closed when configuration is missing."""
    rule = active("household_suspension")
    if rule is None:
        raise ValidationError("Household suspension rules are unavailable.")
    value = rule.values.get("reason_max_length")
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValidationError("Household suspension rules are invalid.")
    return value


def notification_policy() -> NotificationPolicy:
    """Return validated active notification rules; never silently invent a policy."""
    rule = active("notifications")
    if rule is None or not isinstance(rule.values, dict):
        raise ValidationError("Notification rules are unavailable.")
    try:
        validate_rule_values("notifications", rule.values)
    except RuleValidationError:
        raise ValidationError("Notification rules are invalid.") from None
    return {
        "retry_delays_seconds": list(rule.values["retry_delays_seconds"]),
        "job_retention_hours": rule.values["job_retention_hours"],
    }
