# AI contribution: 50% or more AI-generated
"""Manager-only store-team endpoints with stale-session write preconditions."""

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

from modules.accounts import team_services
from modules.accounts.api.serializers import InvitationErrorSerializer
from modules.accounts.api.team_serializers import (
    StoreTeamInvitationCreatedSerializer,
    StoreTeamInvitationSerializer,
    StoreTeamSerializer,
)
from modules.accounts.api.views import invitation_exception_handler
from modules.accounts.models import User
from modules.accounts.roles import UserRole

ERRORS = {
    status: InvitationErrorSerializer for status in (400, 401, 403, 404, 409, 503)
}
HEADERS = [
    OpenApiParameter(
        "X-Account-Id",
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        required=False,
        description="Account captured with the team; a session mismatch returns 409.",
    ),
    OpenApiParameter(
        "X-Store-Id",
        OpenApiTypes.UUID,
        OpenApiParameter.HEADER,
        required=False,
        description="Store captured with the team; reassignment returns 409.",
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
        user = request.user
        return bool(
            user.is_authenticated
            and user.is_active
            and getattr(user, "role", None) == UserRole.STORE_MANAGER
            and isinstance(getattr(user, "store_id", None), UUID)
        )


class TeamAPIView(GenericAPIView):
    permission_classes = (IsStoreTeamManager,)

    def get_exception_handler(self) -> Any:
        return team_exception_handler

    def check_account(self, request: Request) -> None:
        expected = request.headers.get("X-Account-Id")
        if expected is not None and expected != str(request.user.pk):
            raise TeamAccountChanged


def team_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, team_services.StoreTeamChanged):
        exc = TeamStoreChanged()
    elif isinstance(exc, team_services.InvitationPending):
        exc = TeamInvitationPending()
    elif isinstance(exc, team_services.MemberNotRemovable):
        exc = TeamMemberNotRemovable()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = PermissionDenied(str(team_services.MANAGER_REQUIRED))
    elif isinstance(exc, User.DoesNotExist):
        exc = NotFound(_("This team member does not exist."))
    elif isinstance(exc, DjangoValidationError) and hasattr(exc, "message_dict"):
        exc = ValidationError(exc.message_dict)
    return invitation_exception_handler(exc, context)


class StoreTeamView(TeamAPIView):
    serializer_class = StoreTeamSerializer
    http_method_names = ("get", "post", "head", "options")

    @extend_schema(
        operation_id="store_team_retrieve",
        tags=["store team"],
        responses={200: StoreTeamSerializer, **ERRORS},
    )
    def get(self, request: Request) -> Response:
        return Response(
            StoreTeamSerializer(team_services.get_store_team(request.user)).data
        )

    @extend_schema(
        operation_id="store_team_invite",
        tags=["store team"],
        parameters=HEADERS,
        request=StoreTeamInvitationSerializer,
        responses={201: StoreTeamInvitationCreatedSerializer, **ERRORS},
    )
    def post(self, request: Request) -> Response:
        self.check_account(request)
        body = StoreTeamInvitationSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        team_services.invite_store_team_member(
            manager=request.user,
            **body.validated_data,
            expected_store_id=request.headers.get("X-Store-Id"),
        )
        return Response({"created": True}, status=201)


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
        self.check_account(request)
        team_services.remove_store_team_member(
            manager=request.user,
            member_id=member_id,
            expected_store_id=request.headers.get("X-Store-Id"),
        )
        return Response(status=204)
