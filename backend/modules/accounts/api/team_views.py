# AI contribution: 50% or more AI-generated
"""Manager-only store-team endpoints with stale-session preconditions."""

from typing import Any
from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiParameter, OpenApiTypes, extend_schema
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from modules.accounts import services, team_services
from modules.accounts.api.serializers import InvitationErrorSerializer, StrictSerializer
from modules.accounts.api.team_serializers import (
    StoreTeamInvitationCreatedSerializer,
    StoreTeamInvitationSerializer,
    StoreTeamPendingInvitationSerializer,
    StoreTeamSerializer,
)
from modules.accounts.api.views import invitation_exception_handler
from modules.accounts.models import Invitation, User

ERRORS = {
    status: InvitationErrorSerializer for status in (400, 401, 403, 404, 409, 503)
}
HEADERS = [
    OpenApiParameter(
        "X-Account-Id",
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        required=False,
        description="Account captured with the team. Invalid UUID returns 400, mismatch returns 409.",
    ),
    OpenApiParameter(
        "X-Store-Id",
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        required=False,
        description="Store captured with the team. Invalid UUID returns 400, reassignment returns 409.",
    ),
]


class TeamAccountChanged(APIException):
    status_code = 409
    default_code = "account_changed"
    default_detail = _(
        "You are now signed in to another account. Reload the store team."
    )


class TeamStoreChanged(APIException):
    status_code = 409
    default_code = "store_changed"
    default_detail = _("Your assigned store changed. Reload the store team.")


class TeamInvitationPending(APIException):
    status_code = 409
    default_code = "invitation_pending"
    default_detail = _(
        "An invitation for this email address is already pending for this store."
    )


class TeamMemberNotRemovable(PermissionDenied):
    default_code = "member_not_removable"
    default_detail = _("Only store staff can be removed from the team.")


class IsStoreTeamManager(BasePermission):
    message = team_services.MANAGER_REQUIRED

    def has_permission(self, request: Request, view: Any) -> bool:
        return team_services.can_manage_store_team(request.user)


def _expected_uuid(request: Request, header: str) -> UUID | None:
    value = request.headers.get(header)
    if value is None:
        return None
    try:
        return UUID(value)
    except ValueError:
        raise ValidationError({header: _("Must be a valid UUID.")}) from None


class TeamAPIView(GenericAPIView):
    permission_classes = (IsStoreTeamManager,)

    def get_exception_handler(self) -> Any:
        return team_exception_handler

    def expected_store(self, request: Request) -> UUID | None:
        expected = _expected_uuid(request, "X-Account-Id")
        if expected is not None and expected != request.user.pk:
            raise TeamAccountChanged
        return _expected_uuid(request, "X-Store-Id")


def team_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, team_services.StoreTeamChanged):
        exc = TeamStoreChanged()
    elif isinstance(exc, services.StoreInvitationPending):
        exc = TeamInvitationPending()
    elif isinstance(exc, team_services.MemberNotRemovable):
        exc = TeamMemberNotRemovable()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDenied(str(team_services.MANAGER_REQUIRED))
    elif isinstance(exc, User.DoesNotExist):
        exc = NotFound(_("This team member does not exist."))
    elif isinstance(exc, Invitation.DoesNotExist):
        exc = NotFound(_("This invitation is no longer pending."))
    elif isinstance(exc, DjangoValidationError) and hasattr(exc, "message_dict"):
        exc = ValidationError(exc.message_dict)
    return invitation_exception_handler(exc, context)


class StoreTeamView(TeamAPIView):
    serializer_class = StoreTeamSerializer
    http_method_names = ("get", "post", "head", "options")

    @extend_schema(
        operation_id="store_team_retrieve",
        tags=["store team"],
        parameters=HEADERS,
        responses={200: StoreTeamSerializer, **ERRORS},
    )
    def get(self, request: Request) -> Response:
        team = team_services.get_store_team(
            request.user, expected_store_id=self.expected_store(request)
        )
        return Response(StoreTeamSerializer(team).data)

    @extend_schema(
        operation_id="store_team_invite",
        tags=["store team"],
        parameters=HEADERS,
        request=StoreTeamInvitationSerializer,
        responses={201: StoreTeamInvitationCreatedSerializer, **ERRORS},
    )
    def post(self, request: Request) -> Response:
        expected_store = self.expected_store(request)
        body = StoreTeamInvitationSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        delivery = team_services.invite_store_team_member(
            manager=request.user,
            **body.validated_data,
            expected_store_id=expected_store,
        )
        return Response({"created": True, "delivery": delivery}, status=201)


class StoreTeamMemberView(TeamAPIView):
    serializer_class = StoreTeamSerializer
    http_method_names = ("delete", "options")

    @extend_schema(
        operation_id="store_team_member_remove",
        tags=["store team"],
        parameters=HEADERS,
        responses={204: None, **ERRORS},
    )
    def delete(self, request: Request, member_id: UUID) -> Response:
        team_services.remove_store_team_member(
            manager=request.user,
            member_id=member_id,
            expected_store_id=self.expected_store(request),
        )
        return Response(status=204)


class StoreTeamInvitationView(TeamAPIView):
    serializer_class = StoreTeamPendingInvitationSerializer
    http_method_names = ("delete", "options")

    @extend_schema(
        operation_id="store_team_invitation_cancel",
        tags=["store team"],
        parameters=HEADERS,
        request=None,
        responses={204: None, **ERRORS},
    )
    def delete(self, request: Request, invitation_id: UUID) -> Response:
        team_services.cancel_store_team_invitation(
            manager=request.user,
            invitation_id=invitation_id,
            expected_store_id=self.expected_store(request),
        )
        return Response(status=204)


class StoreTeamInvitationResendView(TeamAPIView):
    serializer_class = StrictSerializer
    http_method_names = ("post", "options")

    @extend_schema(
        operation_id="store_team_invitation_resend",
        tags=["store team"],
        parameters=HEADERS,
        request=None,
        responses={201: StoreTeamInvitationCreatedSerializer, **ERRORS},
    )
    def post(self, request: Request, invitation_id: UUID) -> Response:
        expected_store = self.expected_store(request)
        self.get_serializer(data=request.data).is_valid(raise_exception=True)
        delivery = team_services.resend_store_team_invitation(
            manager=request.user,
            invitation_id=invitation_id,
            expected_store_id=expected_store,
        )
        return Response({"created": True, "delivery": delivery}, status=201)
