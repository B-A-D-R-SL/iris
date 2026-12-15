# AI contribution: 50% or more AI-generated
"""Receive authenticated ACS delivery reports in the Event Grid schema."""

import json
import logging
from uuid import UUID

from django.conf import settings
from django.db import DatabaseError
from django.http import HttpResponse, JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.views import APIView

from modules.notifications.api.event_grid_auth import (
    EventGridAuthentication,
    IsEventGridCaller,
)
from modules.notifications.bounces import record_bounce
from modules.notifications.recipients import recipient_snapshot

logger = logging.getLogger("iris.notifications")
VALIDATION_EVENT = "Microsoft.EventGrid.SubscriptionValidationEvent"
DELIVERY_EVENT = "Microsoft.Communication.EmailDeliveryReportReceived"
MAX_BODY_BYTES = 1024 * 1024


def _warn(code: str) -> None:
    logger.warning(code, extra={"event": code})


def _refuse(status: int, code: str) -> HttpResponse:
    _warn(code)
    return HttpResponse(status=status)


def _read_events(request: Request) -> list[dict]:
    raw = request.read(MAX_BODY_BYTES + 1)
    media_type = request.content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/json" or len(raw) > MAX_BODY_BYTES:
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
    recipient = recipient_snapshot(data.get("recipient"))
    message_id = data.get("messageId")
    if not recipient:
        raise ValueError
    if not isinstance(message_id, str):
        raise TypeError
    return UUID(message_id), recipient


@extend_schema(exclude=True)
class AcsEventGridView(APIView):
    """Azure sends an Entra bearer token. Browser sessions grant no access."""

    authentication_classes = (EventGridAuthentication,)
    permission_classes = (IsEventGridCaller,)
    renderer_classes = (JSONRenderer,)
    http_method_names = ("post",)

    def post(self, request: Request) -> HttpResponse:
        return _process_events(request)


def _process_events(request: Request) -> HttpResponse:
    try:
        events = _read_events(request)
    except (ValueError, RecursionError):
        return _refuse(400, "acs_event_invalid")

    topic = settings.ACS_EVENT_GRID_TOPIC.casefold()
    for event in events:
        source = event.get("topic")
        if not isinstance(source, str) or source.casefold() != topic:
            return _refuse(403, "acs_event_source_mismatch")
    if request.headers.get("aeg-event-type") == "SubscriptionValidation":
        return _validation_response(events)
    try:
        return _process_reports(events)
    except DatabaseError:
        return _refuse(503, "acs_bounce_unavailable")


def _process_reports(events: list[dict]) -> HttpResponse:
    valid_report = False
    retry_needed = False
    for event in events:
        try:
            target = _bounce_target(event)
        except (TypeError, ValueError):
            _warn("acs_event_invalid")
            continue
        valid_report = True
        if target is not None and not record_bounce(*target):
            retry_needed = True
    # Event Grid acknowledges or retries the whole batch. Already recorded
    # bounces are idempotent, so a pending receipt can safely trigger a retry.
    if retry_needed:
        return HttpResponse(status=503)
    return HttpResponse(status=204 if valid_report else 400)
