# AI contribution: 50% or more AI-generated
"""URL routes for the Iris backend."""

from allauth.headless.constants import Client
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from iris.views import health
from modules.accounts.admin import RateLimitedAdminAuthenticationForm
from modules.accounts.password_reset import SingleUseResetPasswordView
from modules.notifications.api.event_grid import AcsEventGridView

admin.site.login_form = RateLimitedAdminAuthenticationForm

urlpatterns = [
    # Health check
    path("api/health/", health, name="health"),
    path("api/", include("modules.accounts.api.urls")),
    path("api/", include("modules.households.api.urls")),
    # Public listing categories
    path("api/categories/", include("modules.categories.api.urls")),
    path("api/staff/audit/", include("modules.audit.api.urls")),
    path(
        "api/notifications/acs/events/",
        AcsEventGridView.as_view(),
        name="acs-event-grid",
    ),
    path("api/staff/failed-emails/", include("modules.notifications.api.urls")),
    # Notice of assessment file links and downloads for staff (US-18)
    path("api/staff/", include("modules.documents.api.urls")),
    # Category management for admins (US-35)
    path("api/staff/categories/", include("modules.categories.api.staff_urls")),
    # Store pickup lookup and confirmation (US-44)
    path("api/store/pickups/", include("modules.reservations.api.store_urls")),
    # Django admin
    path("admin/", admin.site.urls),
    # Public recovery uses the emailed key as ownership proof for every role.
    # Allauth's browser views enforce CSRF and their own authentication limits.
    path(
        "api/auth/browser/v1/auth/password/reset",
        SingleUseResetPasswordView.as_api_view(client=Client.BROWSER),
        name="single_use_password_reset",
    ),
    path("api/auth/", include("allauth.headless.urls")),
    path("accounts/", include("allauth.urls")),
    path("api/store/", include("modules.listings.api.urls")),
    path("api/store/profile/", include("modules.stores.api.profile_urls")),
    # Household browsing (US-36); the view lives in reservations, see its README.
    path("api/", include("modules.reservations.api.urls")),
    # Public partner application form (US-12)
    path("api/partner-applications/", include("modules.stores.api.urls")),
    # Admin review of partner applications (US-13)
    path(
        "api/staff/partner-applications/",
        include("modules.stores.api.staff_urls"),
    ),
    # Admin store management (US-14)
    path("api/staff/stores/", include("modules.stores.api.staff_store_urls")),
    # API documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
]
