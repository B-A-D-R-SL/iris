# AI contribution: 50% or more AI-generated
"""Explicit HTTP fields: never allow a client to set status, staff IDs or audit data."""

from collections.abc import Mapping
from typing import Any

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from modules.common.api.fields import CanadianPhoneField, PostalCodeField
from modules.households.account_link_queries import REASONS, STATUSES, account_link
from modules.households.domain.person import valid_name, validate_birth_date
from modules.households.exceptions import HouseholdUnavailable
from modules.households.limits import max_household_people
from modules.households.messages import domain_error_message
from modules.households.models import Household, Member
from modules.households.policies import suspension_actions
from modules.rules import queries as rule_queries


class RejectUnknownFieldsMixin:
    def to_internal_value(self, data: Any) -> dict[str, Any]:
        if isinstance(data, Mapping):
            unknown = set(data) - set(self.fields)  # type: ignore[attr-defined]
            if unknown:
                raise serializers.ValidationError(
                    {
                        key: _("This field cannot be submitted.")
                        for key in sorted(unknown)
                    }
                )
        return super().to_internal_value(data)  # type: ignore[misc, no-any-return]


class NameField(serializers.CharField):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(max_length=100, trim_whitespace=True, **kwargs)

    def to_internal_value(self, data: Any) -> str:
        value = super().to_internal_value(data)
        if not valid_name(value):
            raise serializers.ValidationError(
                _("Use letters, spaces, apostrophes or hyphens.")
            )
        return value


class HolderInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    first_name = NameField()
    last_name = NameField()
    date_of_birth = serializers.DateField()
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    phone = CanadianPhoneField()
    preferred_language = serializers.ChoiceField(
        choices=Household._meta.get_field("preferred_language").choices,
        default="fr",
    )

    def validate_date_of_birth(self, value):
        try:
            validate_birth_date(value, timezone.localdate(), holder=True)
        except ValueError as exc:
            raise serializers.ValidationError(domain_error_message(exc)) from exc
        return value

    def validate_email(self, value):
        return value.lower().strip() if value else None


class AddressInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    street_number = serializers.RegexField(
        r"^\d{1,8}[a-zA-Z]?(?:[/\-]\d{1,3})?$", max_length=10
    )
    street_name = serializers.CharField(min_length=2, max_length=120)
    unit = serializers.CharField(
        max_length=10, allow_blank=True, allow_null=True, required=False
    )
    city = serializers.CharField(max_length=80, min_length=1)
    province = serializers.ChoiceField(choices=["QC"], required=False, default="QC")
    postal_code = PostalCodeField()


EDITABLE_MEMBER_RELATIONS = [
    relation
    for relation, _ in Member.Relation.choices
    if relation != Member.Relation.HOLDER
]


class MemberInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    first_name = NameField()
    last_name = NameField()
    date_of_birth = serializers.DateField()
    relation = serializers.ChoiceField(choices=EDITABLE_MEMBER_RELATIONS)

    def validate_date_of_birth(self, value):
        try:
            validate_birth_date(value, timezone.localdate())
        except ValueError as exc:
            raise serializers.ValidationError(domain_error_message(exc)) from exc
        return value


class MemberEditInputSerializer(MemberInputSerializer):
    id = serializers.UUIDField(required=False)


@extend_schema_field(MemberInputSerializer(many=True))
class CompleteMembersField(serializers.Field):
    """Validate complete member rows even on a partial draft update."""

    member_serializer = MemberInputSerializer

    def to_internal_value(self, data: Any) -> list[dict[str, Any]]:
        if not isinstance(data, list):
            raise serializers.ValidationError(
                _("Send the household members as a list.")
            )
        members = self.member_serializer(data=data, many=True)
        if not members.is_valid():
            errors = members.errors
            # One entry per member, so errors read "members[1].relation" like other lists.
            if isinstance(errors, Mapping):
                errors = [errors.get(index, {}) for index in range(len(data))]
            raise serializers.ValidationError(errors)
        return list(members.validated_data)


@extend_schema_field(MemberEditInputSerializer(many=True))
class CompleteMemberEditsField(CompleteMembersField):
    member_serializer = MemberEditInputSerializer


class WalkInDraftInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    holder = HolderInputSerializer(required=False)
    address = AddressInputSerializer(required=False)
    members = CompleteMembersField(required=False)
    identity_checked_in_person = serializers.BooleanField(required=False)
    consent_data_processing = serializers.BooleanField(required=False)

    def validate_members(self, members):
        """The holder already occupies one place in the household."""
        limit = max_household_people()
        if len(members) > limit - 1:
            raise serializers.ValidationError(
                _("Add at most %(limit)s people besides the holder.")
                % {"limit": limit - 1}
            )
        return members

    def validate_address(self, address):
        address.pop("province", None)  # fixed QC; never stored as a free-form province.
        return address


class WalkInDraftEditInputSerializer(WalkInDraftInputSerializer):
    members = CompleteMemberEditsField(required=False)


class HouseholdErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    fields = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField())
    )


class MemberReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Member
        fields = ("id", "first_name", "last_name", "date_of_birth", "relation")
        read_only_fields = fields


class WalkInSubmissionInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    """Submit saved data; no input fields are allowed."""


class WalkInSubmissionReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Household
        fields = ("id", "status", "status_reason", "submitted_at")
        read_only_fields = fields


class HouseholdStatusInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    """Accept a reason whose policy limits are enforced by the service."""

    reason = serializers.CharField(trim_whitespace=True)


class HouseholdStatusReadSerializer(serializers.ModelSerializer):
    """Return the status fields changed by a suspension action."""

    class Meta:
        model = Household
        fields = ("id", "status", "status_reason", "expires_at")
        read_only_fields = fields


class AccountLinkSerializer(serializers.Serializer):
    """A file's account state, decided by account_link_queries (US-93).

    The account's names are set only for can_link, for the ID check.
    """

    status = serializers.ChoiceField(choices=STATUSES, read_only=True)
    reason = serializers.ChoiceField(choices=REASONS, allow_blank=True, read_only=True)
    account_first_name = serializers.CharField(read_only=True, allow_null=True)
    account_last_name = serializers.CharField(read_only=True, allow_null=True)


class LinkAccountInputSerializer(RejectUnknownFieldsMixin, serializers.Serializer):
    """Staff confirm they compared the person's ID with the name on the account."""

    identity_confirmed = serializers.BooleanField()

    def validate_identity_confirmed(self, value: bool) -> bool:
        """Linking without the ID check is refused."""
        if not value:
            raise serializers.ValidationError(
                _("Confirm that you checked the person's ID.")
            )
        return value


class WalkInDraftReadSerializer(serializers.ModelSerializer):
    members = MemberReadSerializer(many=True, read_only=True)
    created_by_email = serializers.EmailField(
        source="created_by.email", read_only=True, allow_null=True
    )
    verified_by_email = serializers.EmailField(
        source="verified_by.email", read_only=True, allow_null=True
    )
    allowed_actions = serializers.SerializerMethodField()
    reason_max_length = serializers.SerializerMethodField()
    max_people = serializers.SerializerMethodField()
    account = serializers.SerializerMethodField()

    @extend_schema_field(AccountLinkSerializer)
    def get_account(self, household: Household) -> dict[str, Any]:
        """The account state staff see: linked, linkable, invited and so on."""
        return dict(AccountLinkSerializer(account_link(household)).data)

    def get_allowed_actions(self, household: Household) -> list[str]:
        """Return only actions currently authorized for the requesting user."""
        request = self.context.get("request")
        return suspension_actions(household, getattr(request, "user", None))

    def get_reason_max_length(self, household: Household) -> int:
        """Expose the active server limit used by status-action forms."""
        return rule_queries.household_suspension_reason_max_length()

    def get_max_people(self, household: Household) -> int | None:
        """The active household size, holder included; null while it is unavailable."""
        try:
            return max_household_people()
        except HouseholdUnavailable:
            return None

    class Meta:
        model = Household
        fields = (
            "id",
            "channel",
            "status",
            "status_reason",
            "member_number",
            "email",
            "preferred_language",
            "phone",
            "street_number",
            "street_name",
            "unit",
            "city",
            "postal_code",
            "identity_checked_in_person",
            "consent_data_processing_at",
            "consent_text_version",
            "members",
            "created_by_email",
            "created_at",
            "updated_at",
            "expires_at",
            "verified_by_email",
            "verified_at",
            "allowed_actions",
            "reason_max_length",
            "max_people",
            "account",
        )
        read_only_fields = fields
