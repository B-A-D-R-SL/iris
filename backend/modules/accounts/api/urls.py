# AI contribution: 50% or more AI-generated
"""URL routes for account endpoints."""

from django.urls import path

from modules.accounts.api.team_views import (
    StoreTeamInvitationResendView,
    StoreTeamInvitationView,
    StoreTeamMemberView,
    StoreTeamView,
)
from modules.accounts.api.views import AcceptInvitationView, CurrentUserView

urlpatterns = [
    path("me/", CurrentUserView.as_view(), name="current-user"),
    path("store/team/", StoreTeamView.as_view(), name="store-team"),
    path(
        "store/team/invitations/<uuid:invitation_id>/",
        StoreTeamInvitationView.as_view(),
        name="store-team-invitation",
    ),
    path(
        "store/team/invitations/<uuid:invitation_id>/resend/",
        StoreTeamInvitationResendView.as_view(),
        name="store-team-invitation-resend",
    ),
    path(
        "store/team/<uuid:member_id>/",
        StoreTeamMemberView.as_view(),
        name="store-team-member",
    ),
    path(
        "invitations/accept/",
        AcceptInvitationView.as_view(),
        name="invitation-accept",
    ),
]
