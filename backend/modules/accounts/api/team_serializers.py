# AI contribution: 50% or more AI-generated
"""The store-team read, invitation and completion contracts (US-06)."""

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from modules.accounts.api.serializers import StrictSerializer
from modules.accounts.team_services import TEAM_ROLES


class TeamTextField(serializers.CharField):
    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class TeamEmailField(serializers.EmailField):
    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data).lower()


class StoreTeamMemberSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=TEAM_ROLES)
    can_remove = serializers.BooleanField()


class StoreTeamSerializer(serializers.Serializer):
    store_id = serializers.UUIDField()
    members = StoreTeamMemberSerializer(many=True)
    invitable_roles = serializers.ListField(
        child=serializers.ChoiceField(choices=TEAM_ROLES)
    )


class StoreTeamInvitationSerializer(StrictSerializer):
    first_name = TeamTextField(max_length=100)
    last_name = TeamTextField(max_length=100)
    email = TeamEmailField(max_length=254)
    role = serializers.ChoiceField(
        choices=TEAM_ROLES,
        error_messages={"invalid_choice": _("Choose store staff or store manager.")},
    )


class StoreTeamInvitationCreatedSerializer(serializers.Serializer):
    created = serializers.BooleanField(read_only=True)
