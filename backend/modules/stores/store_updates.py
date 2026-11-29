# AI contribution: 50% or more AI-generated
"""Shared validated persistence for admin and manager store edits."""

from collections.abc import Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from modules.audit import services as audit_services
from modules.stores.domain import store_rules
from modules.stores.domain.profile_rules import profile_hours
from modules.stores.models import Store

EDITABLE_STORE_FIELDS = frozenset(
    {
        "name",
        "street_number",
        "street_name",
        "unit",
        "city",
        "postal_code",
        "phone",
        "email",
        "opening_hours",
        "pickup_instructions",
    }
)
PROFILE_FIELDS = frozenset({"phone", "email", "opening_hours", "pickup_instructions"})
HOURS_MESSAGES = {
    store_rules.HOURS_NOT_A_WEEK: _("Enter the opening hours for every day."),
    store_rules.HOURS_INVALID_TIME: _("Enter times as HH:MM."),
    store_rules.HOURS_CLOSE_BEFORE_OPEN: _(
        "The closing time must be after the opening time."
    ),
    store_rules.HOURS_NO_OPEN_DAY: _("The store must be open at least one day."),
}


def _apply_changes(store: Store, changes: Mapping[str, Any]) -> None:
    for field, value in changes.items():
        if field == "opening_hours":
            codes = store_rules.weekly_hours_errors(value)
            if codes:
                raise ValidationError(
                    {
                        "opening_hours": [
                            str(HOURS_MESSAGES[code]) for code in codes.values()
                        ]
                    }
                )
            value = store_rules.schedule_with_notes(
                value, profile_hours(store.opening_hours)
            )
        elif isinstance(value, str):
            value = value.strip()
            if field in {"unit", "pickup_instructions"} and not value:
                value = None
        setattr(store, field, value)


def update_fields(
    store: Store, changes: Mapping[str, Any], actor: Any, allowed: frozenset[str]
) -> tuple[Store, bool]:
    """Caller owns authorization and the row lock; only real changes are audited."""
    unknown = sorted(set(changes) - allowed)
    if unknown:
        raise ValidationError(
            {field: _("This field cannot be changed.") for field in unknown}
        )
    before = {field: getattr(store, field) for field in changes}
    _apply_changes(store, changes)
    store.full_clean(
        exclude=[f.name for f in Store._meta.fields if f.name not in changes]
    )
    changed = store_rules.changed_fields(
        before, {field: getattr(store, field) for field in changes}
    )
    if not changed:
        return Store.objects.get(pk=store.pk), False
    store.save(update_fields=[*changed, "updated_at"])
    audit_services.record(
        actor, "update", "store", store.pk, {"fields": ",".join(changed)}
    )
    return store, True
