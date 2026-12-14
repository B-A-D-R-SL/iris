# AI contribution: 50% or more AI-generated
"""Read the file status for the signed-in household's home screen."""

from datetime import UTC
from typing import Any
from uuid import UUID

from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.cache import never_cache
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from iris.api import exception_handler
from modules.accounts.queries import is_beneficiary
from modules.households.api.serializers import HouseholdErrorSerializer
from modules.households.models import Household
from modules.households.queries import held_file_status

ACCOUNT_HEADER = "X-Account-Id"


class IsActiveBeneficiary(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return is_beneficiary(request.user)


class HouseholdFileNotLinked(NotFound):
    default_code = "household_not_linked"


class HouseholdHomeAccountChanged(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_code = "account_changed"
    default_detail = _("The request was refused.")


class HouseholdHomeSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Household.Status.choices)
    expires_at = serializers.DateTimeField(allow_null=True, default_timezone=UTC)
    days_left = serializers.IntegerField(min_value=0, allow_null=True)
    show_renewal = serializers.BooleanField()
    refresh_after_ms = serializers.IntegerField(
        min_value=1,
        allow_null=True,
        help_text="Time until the next change due to expiry.",
    )


def _home_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is not None and (detail := response.data.get("detail")) is not None:
        response.data = {
            "code": detail.code,
            "message": str(detail),
            "fields": {},
        }
    return response


@method_decorator(never_cache, name="dispatch")
class HouseholdHomeView(GenericAPIView):
    """Only the active beneficiary who holds the file can read its summary."""

    serializer_class = HouseholdHomeSerializer
    permission_classes = (IsActiveBeneficiary,)
    http_method_names = ("get", "head", "options")

    def get_exception_handler(self) -> Any:
        return _home_exception_handler

    @extend_schema(
        summary="Status and expiry of the signed-in household's file",
        tags=["households"],
        parameters=[
            OpenApiParameter(
                ACCOUNT_HEADER,
                OpenApiTypes.UUID,
                OpenApiParameter.HEADER,
                description="Expected account ID. A changed session returns 409.",
            )
        ],
        responses={
            200: HouseholdHomeSerializer,
            401: HouseholdErrorSerializer,
            403: HouseholdErrorSerializer,
            404: HouseholdErrorSerializer,
            409: HouseholdErrorSerializer,
        },
    )
    def get(self, request: Request) -> Response:
        expected_account = request.headers.get(ACCOUNT_HEADER)
        if expected_account is not None:
            try:
                account_id = UUID(expected_account)
            except ValueError:
                raise HouseholdHomeAccountChanged from None
            if account_id != request.user.pk:
                raise HouseholdHomeAccountChanged

        summary = held_file_status(request.user.pk, at=timezone.now())
        if summary is None:
            raise HouseholdFileNotLinked
        return Response(self.get_serializer(summary).data)
