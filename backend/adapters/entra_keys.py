# AI contribution: 50% or more AI-generated
"""Fetch and cache the signing keys for an Entra tenant."""

from functools import lru_cache
from threading import Lock
from time import monotonic

import jwt


class EntraSigningKeys:
    def __init__(self, tenant: str) -> None:
        self.client = jwt.PyJWKClient(
            f"https://login.microsoftonline.com/{tenant}/discovery/v2.0/keys",
            timeout=3,
        )
        self._refresh_lock = Lock()
        self._next_refresh = 0.0

    def find(self, key_id: str) -> jwt.PyJWK | None:
        with self._refresh_lock:
            key = jwt.PyJWKClient.match_kid(self.client.get_signing_keys(), key_id)
            if key is not None:
                return key

            now = monotonic()
            if now < self._next_refresh:
                # Event Grid retries a 503. A 403 during rotation would lose the event.
                raise jwt.PyJWKClientError("entra_key_refresh_deferred")
            self._next_refresh = now + 30
            keys = self.client.get_signing_keys(refresh=True)
            return jwt.PyJWKClient.match_kid(keys, key_id)


@lru_cache(maxsize=4)
def entra_keys(tenant: str) -> EntraSigningKeys:
    return EntraSigningKeys(tenant)
