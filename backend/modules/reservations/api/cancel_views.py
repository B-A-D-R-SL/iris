# AI contribution: 50% or more AI-generated
"""Cancel a reservation (US-43): POST /api/reservations/{id}/cancel/.

Thin: check the role, find the household the signed-in user holds and call
``cancellation_services.cancel_reservation``. The household always comes from
the signed-in user, and another household's reservation gets the same answer
as one that does not exist.
"""

from typing import Any
from uuid import UUID

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView, exception_handler

from modules.households import queries as household_queries
from modules.reservations import cancellation_services
from modules.reservations.api.cancel_serializers import CancelledReservationSerializer
from modules.reservations.api.permissions import IsBeneficiary
from modules.reservations.api.serializers import BrowseErrorSerializer
from modules.reservations.domain import cancellation
from modules.reservations.domain.cancellation import CancellationRefused

# Each refusal: (HTTP status, message). Messages are fixed, never an
# exception's own text.
REFUSALS = {
    cancellation.UNKNOWN_RESERVATION: (
        status.HTTP_404_NOT_FOUND,
        _("This reservation does not exist."),
    ),
    cancellation.ALREADY_PICKED_UP: (
        status.HTTP_409_CONFLICT,
        _("This reservation was already picked up."),
    ),
    cancellation.ALREADY_CANCELLED: (
        status.HTTP_409_CONFLICT,
        _("This reservation is already cancelled."),
    ),
    cancellation.WINDOW_ENDED: (
        status.HTTP_409_CONFLICT,
        _("The pickup window has ended. This reservation can no longer be cancelled."),
    ),
}
STATUS_MESSAGES = {
    status.HTTP_401_UNAUTHORIZED: _("Sign in to cancel a reservation."),
    status.HTTP_403_FORBIDDEN: _("Only household accounts have reservations."),
    status.HTTP_405_METHOD_NOT_ALLOWED: _("Reservations can only be cancelled here."),
}


def cancel_exception_handler(
    exc: Exception, context: dict[str, Any]
) -> Response | None:
    """Errors as { code, message, fields }, using fixed, translated messages."""
    if isinstance(exc, CancellationRefused):
        http_status, message = REFUSALS[exc.code]
        return Response(
            {"code": exc.code, "message": str(message), "fields": {}},
            status=http_status,
        )
    response = exception_handler(exc, context)
    if response is None:
        return None
    data = response.data if isinstance(response.data, dict) else {}
    response.data = {
        "code": getattr(data.get("detail"), "code", None) or "request_refused",
        "message": str(
            STATUS_MESSAGES.get(response.status_code, _("The request was refused."))
        ),
        "fields": {},
    }
    return response


@extend_schema_view(
    post=extend_schema(
        operation_id="reservations_cancel",
        summary="Cancel a reservation of the signed-in household",
        tags=["reservations"],
        request=None,
        responses={
            200: CancelledReservationSerializer,
            401: BrowseErrorSerializer,
            403: BrowseErrorSerializer,
            404: BrowseErrorSerializer,
            409: BrowseErrorSerializer,
        },
    )
)
class CancelReservationView(APIView):
    """Give the units back; during the pickup window it is marked late."""

    permission_classes = (IsBeneficiary,)
    http_method_names = ("post", "options")

    def get_exception_handler(self) -> Any:
        """Use the { code, message, fields } error shape for this view."""
        return cancel_exception_handler

    def post(self, request: Request, id: UUID) -> Response:
        """Cancel, or answer why the reservation cannot be cancelled."""
        # Any file status: an expired household can still give goods back.
        household_id = household_queries.held_household_id(request.user.pk)
        cancelled = cancellation_services.cancel_reservation(id, household_id)
        return Response(CancelledReservationSerializer(cancelled).data)
