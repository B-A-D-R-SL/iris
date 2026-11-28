# AI contribution: 50% or more AI-generated
"""The manager's own store profile (US-15)."""

from django.urls import path

from modules.stores.api.profile_views import StoreProfileView

urlpatterns = [path("", StoreProfileView.as_view(), name="store-profile")]
