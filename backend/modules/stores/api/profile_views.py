# AI contribution: 50% or more AI-generated
"""Read and edit the signed-in manager's store without accepting a target ID."""

from typing import Any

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

from modules.stores import queries, services
from modules.stores.api.profile_serializers import (
    ManagerStoreProfileSerializer,
    ManagerStoreProfileUpdateSerializer,
)
from modules.stores.api.serializers import PartnerApplicationErrorSerializer
from modules.stores.api.views import application_exception_handler
from modules.stores.models import Store
from modules.stores.permissions import manager_store_id

ERRORS = {code: PartnerApplicationErrorSerializer for code in (400, 401, 403, 404, 409)}


class ProfileAccountChanged(APIException):
    status_code = 409
    default_code = "account_changed"
    default_detail = _(
        "You are now signed in to another account. Reload the store profile."
    )


class ProfileStoreChanged(APIException):
    status_code = 409
    default_code = "store_changed"
    default_detail = _("Your assigned store changed. Reload the store profile.")


class ProfileOpeningHoursChanged(APIException):
    status_code = 409
    default_code = "opening_hours_changed"
    default_detail = _(
        "Opening hours changed since you opened this profile. Reload before saving."
    )


class IsStoreManager(BasePermission):
    message = _("Only a store manager can manage their store profile.")

    def has_permission(self, request: Request, view: Any) -> bool:
        try:
            manager_store_id(request.user)
        except DjangoPermissionDenied:
            return False
        return True


class StoreProfileView(GenericAPIView):
    serializer_class = ManagerStoreProfileSerializer
    permission_classes = (IsStoreManager,)
    http_method_names = ("get", "patch", "head", "options")

    def get_exception_handler(self) -> Any:
        return application_exception_handler

    @extend_schema(
        operation_id="store_profile_retrieve",
        tags=["store profile"],
        responses={200: ManagerStoreProfileSerializer, **ERRORS},
    )
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        store = queries.manager_store_profile(request.user)
        if store is None:
            raise NotFound(_("This store does not exist."))
        return Response(ManagerStoreProfileSerializer(store).data)

    @extend_schema(
        operation_id="store_profile_partial_update",
        tags=["store profile"],
        parameters=[
            OpenApiParameter(
                "X-Account-Id",
                OpenApiTypes.UUID,
                OpenApiParameter.HEADER,
                required=False,
                description="Account that edited the draft; a session mismatch returns 409.",
            ),
            OpenApiParameter(
                "X-Store-Id",
                OpenApiTypes.UUID,
                OpenApiParameter.HEADER,
                required=False,
                description="Store captured with the draft; reassignment returns 409.",
            ),
            OpenApiParameter(
                "X-Opening-Hours-Version",
                OpenApiTypes.STR,
                OpenApiParameter.HEADER,
                required=False,
                description="Original hours token; stale hour edits return 409.",
            ),
        ],
        request=ManagerStoreProfileUpdateSerializer,
        responses={200: ManagerStoreProfileSerializer, **ERRORS},
    )
    def patch(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        expected = request.headers.get("X-Account-Id")
        if expected is not None and expected != str(request.user.pk):
            raise ProfileAccountChanged()
        body = ManagerStoreProfileUpdateSerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        try:
            store = services.update_store_profile(
                body.validated_data,
                request.user,
                expected_store_id=request.headers.get("X-Store-Id"),
                expected_hours_version=request.headers.get("X-Opening-Hours-Version"),
            )
        except services.StoreProfileChanged as exc:
            raise ProfileStoreChanged() from exc
        except services.OpeningHoursChanged as exc:
            raise ProfileOpeningHoursChanged() from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        except Store.DoesNotExist as exc:
            raise NotFound(_("This store does not exist.")) from exc
        except DjangoValidationError as exc:
            fields = (
                exc.message_dict
                if hasattr(exc, "message_dict")
                else {"non_field_errors": exc.messages}
            )
            raise ValidationError(fields) from exc
        return Response(ManagerStoreProfileSerializer(store).data)
