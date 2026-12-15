# AI contribution: 50% or more AI-generated
"""Authenticate Event Grid delivery with the configured Entra application."""

from functools import lru_cache

import jwt
from django.conf import settings

EVENT_GRID_ROLE = "AzureEventGridSecureWebhookSubscriber"


@lru_cache(maxsize=4)
def _signing_keys(tenant: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys",
        timeout=3,
    )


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
        # Use the cached key set. Unknown IDs cannot force a remote refresh.
        signing_key = jwt.PyJWKClient.match_kid(
            _signing_keys(tenant).get_signing_keys(), header["kid"]
        )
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

    roles = claims.get("roles")
    return (
        claims.get("tid") == tenant
        and claims.get("ver") == "2.0"
        and claims.get("azp") == event_grid_client
        and "scp" not in claims
        and isinstance(roles, list)
        and EVENT_GRID_ROLE in roles
    )
