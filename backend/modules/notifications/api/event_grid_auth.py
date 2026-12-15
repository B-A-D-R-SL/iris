# AI contribution: 50% or more AI-generated
"""Authenticate Event Grid delivery with the configured Entra application."""

import logging

import jwt
from django.conf import settings
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from adapters.entra_keys import entra_keys

EVENT_GRID_ROLE = "AzureEventGridSecureWebhookSubscriber"


def verify_event_grid(authorization: str) -> bool:
    """Return false for unauthorized callers; let signing-key outages be retried."""
    tenant = settings.ACS_EVENT_GRID_TENANT_ID
    audience = settings.ACS_EVENT_GRID_AUDIENCE
    event_grid_client = settings.ACS_EVENT_GRID_CLIENT_ID
    if not (
        tenant and audience and event_grid_client and settings.ACS_EVENT_GRID_TOPIC
    ):
        return False
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        return False

    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
            return False
        signing_key = entra_keys(tenant).find(header["kid"])
        if signing_key is None:
            return False
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=audience,
            issuer=f"https://login.microsoftonline.com/{tenant}/v2.0",
            options={"require": ["exp", "nbf", "iss", "aud"], "strict_aud": True},
        )
    except jwt.InvalidTokenError:
        return False

    return _is_event_grid_application(claims, tenant, event_grid_client)


def _is_event_grid_application(
    claims: dict[str, object], tenant: str, event_grid_client: str
) -> bool:
    """Require the configured application identity and reject delegated tokens."""
    roles = claims.get("roles")
    return (
        claims.get("tid") == tenant
        and claims.get("ver") == "2.0"
        and claims.get("azp") == event_grid_client
        and "scp" not in claims
        and isinstance(roles, list)
        and EVENT_GRID_ROLE in roles
    )


logger = logging.getLogger("iris.notifications")


class EventGridPrincipal:
    """The verified machine identity, independent of Iris user accounts."""

    is_authenticated = True


class SigningKeysUnavailable(APIException):
    status_code = 503
    default_detail = "Event Grid signing keys are unavailable."
    default_code = "acs_signing_keys_unavailable"


class EventGridAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[EventGridPrincipal, None] | None:
        try:
            allowed = verify_event_grid(request.headers.get("Authorization", ""))
        except jwt.PyJWKClientError:
            logger.warning(
                "acs_signing_keys_unavailable",
                extra={"event": "acs_signing_keys_unavailable"},
            )
            raise SigningKeysUnavailable from None
        if not allowed:
            logger.warning(
                "acs_event_unauthorized", extra={"event": "acs_event_unauthorized"}
            )
            return None
        return EventGridPrincipal(), None


class IsEventGridCaller(BasePermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        return isinstance(request.user, EventGridPrincipal)
