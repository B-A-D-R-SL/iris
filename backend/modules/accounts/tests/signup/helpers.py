# AI contribution: 50% or more AI-generated
"""Requests and response checks shared by the US-02 signup tests."""

from typing import Any

SIGNUP = "/api/auth/browser/v1/auth/signup"
LOGIN = "/api/auth/browser/v1/auth/login"
EMAIL = "new-applicant@example.test"
PASSWORD = "Uncommon-secret-9146!"


def sign_up(client: Any, **overrides: Any) -> Any:
    """Post a valid signup; an override of None leaves that field out."""
    body = {
        "email": EMAIL,
        "password": PASSWORD,
        "preferred_language": "en",
        "accept_terms": True,
    } | overrides
    payload = {key: value for key, value in body.items() if value is not None}
    return client.post(SIGNUP, payload, content_type="application/json")


def pending_verification(response: Any) -> bool:
    """allauth's answer while an email waits for confirmation (no session)."""
    if response.status_code != 401:
        return False
    flows = response.json()["data"]["flows"]
    return {"id": "verify_email", "is_pending": True} in [
        {key: flow.get(key) for key in ("id", "is_pending")} for flow in flows
    ]


def field_errors(response: Any) -> list[tuple[str, str]]:
    """The (param, code) pairs of a 400 answer."""
    return [
        (error.get("param"), error.get("code")) for error in response.json()["errors"]
    ]


VERIFY = "/api/auth/browser/v1/auth/email/verify"
VERIFY_PATH = "/verify-email/"


def confirmation_key(job: dict[str, Any]) -> str:
    """The key in a queued confirmation email's link, decoded as the browser does."""
    from urllib.parse import unquote

    from django.conf import settings

    url = str(job["context"]["confirmation_url"])
    prefix = settings.PUBLIC_APP_ORIGIN + VERIFY_PATH
    assert url.startswith(prefix), "the link must open the frontend's confirm page"
    return unquote(url.removeprefix(prefix))


def verify(client: Any, key: str) -> Any:
    return client.post(VERIFY, {"key": key}, content_type="application/json")


def error_code(response: Any) -> str:
    [error] = response.json()["errors"]
    return str(error["code"])
