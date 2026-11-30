# AI contribution: 50% or more AI-generated
"""Manager profile reads and the four-field PATCH contract (US-15)."""

from collections.abc import Mapping
from typing import Any

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from modules.stores.api.staff_store_serializers import (
    DayHoursSerializer,
    OpeningHoursSerializer,
)
from modules.stores.domain.profile_rules import opening_hours_version, profile_hours
from modules.stores.models import Store
from modules.stores.store_updates import PROFILE_FIELDS


class ProfileOpeningHoursSerializer(OpeningHoursSerializer):
    """Unset and legacy schedules read as nullable days plus inherited notes."""

    def to_representation(self, instance: object) -> dict[str, Any]:
        return super().to_representation(profile_hours(instance))


class ManagerStoreProfileSerializer(serializers.ModelSerializer):
    opening_hours = ProfileOpeningHoursSerializer()
    opening_hours_version = serializers.SerializerMethodField()

    def get_opening_hours_version(self, store: Store) -> str:
        return opening_hours_version(store.opening_hours)

    class Meta:
        model = Store
        fields = (
            "id",
            "name",
            "street_number",
            "street_name",
            "unit",
            "city",
            "postal_code",
            "phone",
            "email",
            "opening_hours",
            "opening_hours_version",
            "pickup_instructions",
            "is_active",
        )
        read_only_fields = fields


class ProfileWeekSerializer(serializers.Serializer):
    """A replacement week has seven days and never accepts inherited notes."""

    mon = DayHoursSerializer(allow_null=True)
    tue = DayHoursSerializer(allow_null=True)
    wed = DayHoursSerializer(allow_null=True)
    thu = DayHoursSerializer(allow_null=True)
    fri = DayHoursSerializer(allow_null=True)
    sat = DayHoursSerializer(allow_null=True)
    sun = DayHoursSerializer(allow_null=True)


@extend_schema_field(ProfileWeekSerializer)
class ProfileHoursField(serializers.JSONField):
    """Keep raw nested keys so the domain rejects unknown days/time properties."""

    def to_internal_value(self, data: Any) -> Any:
        value = super().to_internal_value(data)
        if isinstance(value, Mapping) and "notes" in value:
            raise serializers.ValidationError(_("This field cannot be changed."))
        return value


class ManagerStoreProfileUpdateSerializer(serializers.Serializer):
    phone = serializers.CharField(required=False, allow_blank=True)
    email = serializers.CharField(required=False, allow_blank=True)
    opening_hours = ProfileHoursField(required=False)
    pickup_instructions = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        unknown = sorted(set(self.initial_data) - PROFILE_FIELDS)
        if unknown:
            raise serializers.ValidationError(
                {field: [_("This field cannot be changed.")] for field in unknown}
            )
        return attrs
