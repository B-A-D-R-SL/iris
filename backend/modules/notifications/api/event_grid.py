# AI contribution: 50% or more AI-generated
"""Receive authenticated ACS delivery reports in the Event Grid schema."""

import json
import logging
from uuid import UUID

import jwt
from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from modules.notifications.api.event_grid_auth import verify_event_grid
from modules.notifications.bounces import record_bounce

logger = logging.getLogger("iris.notifications")
VALIDATION_EVENT = "Microsoft.EventGrid.SubscriptionValidationEvent"
DELIVERY_EVENT = "Microsoft.Communication.EmailDeliveryReportReceived"
MAX_BODY_BYTES = 1024 * 1024


def _refuse(status: int, code: str) -> HttpResponse:
    logger.warning(code, extra={"event": code})
    return HttpResponse(status=status)


def _read_events(request: HttpRequest) -> list[dict]:
    raw = request.read(MAX_BODY_BYTES + 1)
    if request.content_type != "application/json" or len(raw) > MAX_BODY_BYTES:
        raise ValueError
    events = json.loads(raw)
    if not isinstance(events, list) or not events:
        raise ValueError
    if any(not isinstance(event, dict) for event in events):
        raise ValueError
    return events


def _validation_response(events: list[dict]) -> HttpResponse:
    if len(events) == 1 and events[0].get("eventType") == VALIDATION_EVENT:
        data = events[0].get("data")
        code = data.get("validationCode") if isinstance(data, dict) else None
        if isinstance(code, str) and 0 < len(code) <= 128:
            return JsonResponse({"validationResponse": code})
    return _refuse(400, "acs_event_invalid")


def _bounce_target(event: dict) -> tuple[UUID, str] | None:
    if event.get("eventType") != DELIVERY_EVENT:
        return None
    data = event.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("status"), str):
        raise TypeError
    if data["status"] != "Bounced":
        return None
    recipient = data.get("recipient")
    message_id = data.get("messageId")
    if not isinstance(recipient, str) or not 0 < len(recipient) <= 254:
        raise ValueError
    if not isinstance(message_id, str):
        raise TypeError
    return UUID(message_id), recipient


@csrf_exempt
@require_POST
def acs_event_grid(request: HttpRequest) -> HttpResponse:
    try:
        allowed = verify_event_grid(request.headers.get("Authorization", ""))
    except jwt.PyJWKClientError:
        return _refuse(503, "acs_signing_keys_unavailable")
    if not allowed:
        return _refuse(403, "acs_event_unauthorized")

    try:
        events = _read_events(request)
        topic = settings.ACS_EVENT_GRID_TOPIC.casefold()
        if any(str(event.get("topic", "")).casefold() != topic for event in events):
            return _refuse(403, "acs_event_source_mismatch")
        if request.headers.get("aeg-event-type") == "SubscriptionValidation":
            return _validation_response(events)
        targets = [target for event in events if (target := _bounce_target(event))]
    except (TypeError, ValueError, RecursionError):
        return _refuse(400, "acs_event_invalid")

    results = [record_bounce(*target) for target in targets]
    # Event Grid can retry the batch. Already recorded bounces are idempotent.
    return HttpResponse(status=204 if all(results) else 503)
