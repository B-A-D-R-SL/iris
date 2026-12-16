# AI contribution: 50% or more AI-generated
"""Household routes under /api/: browse (US-36), reserve (US-41), cancel (US-43), history (US-48)."""

from django.urls import path

from modules.reservations.api.cancel_views import CancelReservationView
from modules.reservations.api.history_views import HouseholdHistoryView
from modules.reservations.api.reserve_views import ReserveView
from modules.reservations.api.views import BrowseListingsView

urlpatterns = [
    path("listings/", BrowseListingsView.as_view(), name="listings-browse"),
    path("reservations/", ReserveView.as_view(), name="reservations-create"),
    path("reservations/me/", HouseholdHistoryView.as_view(), name="reservations-mine"),
    path(
        "reservations/<uuid:id>/cancel/",
        CancelReservationView.as_view(),
        name="reservations-cancel",
    ),
]
