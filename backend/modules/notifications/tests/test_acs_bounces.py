# AI contribution: 50% or more AI-generated
"""Verify signed Event Grid delivery through the database and admin API."""

import logging
from time import time
from unittest.mock import Mock
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.db import OperationalError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from adapters.entra_keys import EntraSigningKeys
from adapters.mailer.fake import get_fake_mailer
from modules.notifications.api.event_grid import DELIVERY_EVENT, VALIDATION_EVENT
from modules.notifications.api.event_grid_auth import EVENT_GRID_ROLE
from modules.notifications.models import EmailLog
from modules.notifications.tasks import send_email

TENANT = "dbb9da02-dfa7-4aa8-bdb6-7d7df3c7d89b"
AUDIENCE = "7e698f0a-a3df-4551-8c08-c4c5891f01f5"
CALLER = "fbc78123-cc42-4c80-bbf9-b5ba05dab5b4"
TOPIC = "/subscriptions/iris/resourceGroups/iris/providers/Microsoft.Communication/communicationServices/iris"
RECIPIENT = "recipient@example.test"
PRIVATE = "private delivery diagnostics"


@pytest.fixture
def token_factory(settings, monkeypatch):
    settings.ACS_EVENT_GRID_TENANT_ID = TENANT
    settings.ACS_EVENT_GRID_AUDIENCE = AUDIENCE
    settings.ACS_EVENT_GRID_CLIENT_ID = CALLER
    settings.ACS_EVENT_GRID_TOPIC = TOPIC
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_data = jwt.algorithms.RSAAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    )
    key = jwt.PyJWK.from_dict({**key_data, "kid": "test-key"})
    keys = Mock(spec=EntraSigningKeys)
    keys.find.side_effect = lambda key_id: key if key_id == key.key_id else None
    monkeypatch.setattr(
        "modules.notifications.api.event_grid_auth.entra_keys", lambda tenant: keys
    )

    def make_token(private=private_key, **overrides):
        now = int(time())
        claims = {
            "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
            "tid": TENANT,
            "aud": AUDIENCE,
            "azp": CALLER,
            "roles": [EVENT_GRID_ROLE],
            "ver": "2.0",
            "nbf": now - 1,
            "exp": now + 600,
        }
        claims.update(overrides)
        return jwt.encode(
            claims, private, algorithm="RS256", headers={"kid": "test-key"}
        )

    return make_token


@pytest.fixture
def bounce_logs(caplog, monkeypatch):
    logger = logging.getLogger("iris.notifications")
    monkeypatch.setattr(logger, "propagate", False)
    logger.addHandler(caplog.handler)
    try:
        with caplog.at_level(logging.INFO, logger=logger.name):
            yield caplog
    finally:
        logger.removeHandler(caplog.handler)


def report(message_id, *, status="Bounced", recipient=RECIPIENT, topic=TOPIC):
    return {
        "eventType": DELIVERY_EVENT,
        "topic": topic,
        "data": {
            "messageId": str(message_id),
            "recipient": recipient,
            "status": status,
            "deliveryStatusDetails": {"statusMessage": PRIVATE},
        },
    }


def post(client, token, *events, event_type="Notification"):
    return client.post(
        reverse("acs-event-grid"),
        list(events),
        content_type="application/json",
        headers={"Authorization": f"Bearer {token}", "aeg-event-type": event_type},
    )


# rule: BR-NOTIF-006
# rule: BR-NOTIF-007
@pytest.mark.django_db
def test_worker_receipt_and_bounce_appear_in_admin_api(
    client, token_factory, django_user_model
):
    log = EmailLog.objects.create(
        to_email=RECIPIENT, template_key="file_approved", language="en"
    )
    message_id = uuid4()
    get_fake_mailer().provider_message_id = message_id
    send_email(None, str(log.pk), {}, [])
    log.refresh_from_db()
    assert log.provider_message_id == message_id
    accepted_at = log.sent_at

    token = token_factory()
    assert (
        post(client, token, report(message_id, status="Delivered")).status_code == 204
    )
    assert (
        post(
            client, token, report(message_id, recipient="other@example.test")
        ).status_code
        == 204
    )
    log.refresh_from_db()
    assert log.bounced_at is None

    assert post(client, token, report(message_id)).status_code == 204
    log.refresh_from_db()
    bounced_at = log.bounced_at
    assert bounced_at is not None
    assert post(client, token, report(message_id)).status_code == 204
    log.refresh_from_db()
    assert log.bounced_at == bounced_at
    assert log.status == EmailLog.Status.SENT
    assert log.sent_at == accepted_at

    admin = django_user_model.objects.create_user("admin@example.test", role="admin")
    client.force_login(admin)
    response = client.get(reverse("failed-email-list"))
    assert response.status_code == 200
    [row] = response.json()["results"]
    assert set(row) == {"id", "created_at", "to_email", "template_key"}
    assert row["to_email"] == RECIPIENT
    assert row["template_key"] == "file_approved"
    assert PRIVATE not in response.content.decode()


# rule: BR-NOTIF-007
@pytest.mark.django_db
@pytest.mark.parametrize("include_malformed_report", [False, True])
def test_early_bounce_is_retried_until_message_id_is_saved(
    client, token_factory, include_malformed_report
):
    log = EmailLog.objects.create(
        to_email=RECIPIENT,
        template_key="file_approved",
        language="en",
        status="sending",
    )
    message_id = uuid4()
    token = token_factory()
    events = [report(message_id)]
    if include_malformed_report:
        events.append(report("invalid-id"))
    assert post(client, token, *events).status_code == 503
    EmailLog.objects.filter(pk=log.pk).update(
        status="sent", sent_at=log.created_at, provider_message_id=message_id
    )
    assert post(client, token, *events).status_code == 204
    log.refresh_from_db()
    assert log.bounced_at is not None


# rule: BR-NOTIF-008
@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "another-app"},
        {"iss": "https://untrusted.example.test"},
        {"tid": "other-tenant"},
        {"azp": "another-client"},
        {"roles": []},
        {"scp": "access_as_user"},
        {"exp": 1},
        {"ver": "1.0"},
    ],
)
def test_refuses_signed_tokens_with_untrusted_claims(client, token_factory, claims):
    assert post(client, token_factory(**claims), report(uuid4())).status_code == 403


# rule: BR-NOTIF-008
def test_refusals_log_only_fixed_codes(client, token_factory, bounce_logs):
    bad_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert (
        post(client, token_factory(private=bad_key), report(uuid4())).status_code == 403
    )
    assert (
        post(client, token_factory(), report(uuid4(), topic="other-topic")).status_code
        == 403
    )
    assert post(client, token_factory(), report("invalid-id")).status_code == 400
    codes = {
        r.getMessage() for r in bounce_logs.records if r.name == "iris.notifications"
    }
    assert codes == {
        "acs_event_unauthorized",
        "acs_event_source_mismatch",
        "acs_event_invalid",
    }
    assert PRIVATE not in bounce_logs.text
    assert RECIPIENT not in bounce_logs.text


# rule: BR-NOTIF-008
def test_authenticated_subscription_validation(client, token_factory):
    event = {
        "eventType": VALIDATION_EVENT,
        "topic": TOPIC,
        "data": {"validationCode": "validation-code"},
    }
    response = post(client, token_factory(), event, event_type="SubscriptionValidation")
    assert response.status_code == 200
    assert response.json() == {"validationResponse": "validation-code"}
    assert (
        post(client, "", event, event_type="SubscriptionValidation").status_code == 403
    )


# rule: BR-NOTIF-008
def test_unknown_key_refresh_is_limited_and_new_key_is_accepted(monkeypatch):
    keys = EntraSigningKeys(TENANT)
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key(), as_dict=True)
    new_key = jwt.PyJWK.from_dict({**jwk, "kid": "new-key"})
    get_keys = Mock(side_effect=[[], [new_key], [new_key]])
    monkeypatch.setattr(keys.client, "get_signing_keys", get_keys)
    assert keys.find("new-key") is new_key
    with pytest.raises(jwt.PyJWKClientError, match="entra_key_refresh_deferred"):
        keys.find("unknown-key")
    assert [call.kwargs for call in get_keys.call_args_list] == [
        {},
        {"refresh": True},
        {},
    ]


# rule: BR-NOTIF-008
def test_key_service_outage_remains_retryable(client, token_factory, monkeypatch):
    keys = Mock(spec=EntraSigningKeys)
    keys.find.side_effect = jwt.PyJWKClientError("private provider diagnostic")
    monkeypatch.setattr(
        "modules.notifications.api.event_grid_auth.entra_keys", lambda tenant: keys
    )
    assert post(client, token_factory(), report(uuid4())).status_code == 503


# rule: BR-NOTIF-008
@pytest.mark.django_db
def test_event_grid_requires_bearer_even_with_an_admin_session(
    django_user_model, token_factory
):
    """Exercise the real middleware with browser CSRF checks enabled."""
    message_id = uuid4()
    log = EmailLog.objects.create(
        to_email=RECIPIENT,
        template_key="file_approved",
        language="en",
        status="sent",
        sent_at=timezone.now(),
        provider_message_id=message_id,
    )
    browser = Client(enforce_csrf_checks=True)
    admin = django_user_model.objects.create_user("admin@example.test", role="admin")
    browser.force_login(admin)
    assert post(browser, "", report(message_id)).status_code == 403
    log.refresh_from_db()
    assert log.bounced_at is None

    machine = Client(enforce_csrf_checks=True)
    assert post(machine, token_factory(), report(message_id)).status_code == 204
    log.refresh_from_db()
    assert log.bounced_at is not None


@pytest.fixture
def sent_log():
    return EmailLog.objects.create(
        to_email=RECIPIENT,
        template_key="file_approved",
        language="en",
        status="sent",
        sent_at=timezone.now(),
        provider_message_id=uuid4(),
    )


# rule: BR-NOTIF-007
@pytest.mark.django_db
def test_only_first_matching_bounce_logs_a_safe_event(
    client, token_factory, sent_log, bounce_logs
):
    token = token_factory()
    event = report(sent_log.provider_message_id)
    assert post(client, token, report(uuid4())).status_code == 204
    assert post(client, token, event).status_code == 204
    # A different send to this recipient must not turn a replay into a retry.
    EmailLog.objects.create(
        to_email=RECIPIENT,
        template_key="file_approved",
        language="en",
        status="sending",
    )
    assert post(client, token, event).status_code == 204
    [record] = [r for r in bounce_logs.records if r.name == "iris.notifications"]
    assert record.levelno == logging.INFO
    assert record.event == record.getMessage() == "acs_bounce_recorded"
    assert not record.args and record.exc_info is None
    for value in (RECIPIENT, PRIVATE, token, str(sent_log.provider_message_id)):
        assert value not in bounce_logs.text


# rule: BR-NOTIF-007
def test_bounce_database_failure_is_retryable_and_private(
    client, token_factory, monkeypatch, bounce_logs
):
    monkeypatch.setattr(
        "modules.notifications.api.event_grid.record_bounce",
        Mock(side_effect=OperationalError(PRIVATE)),
    )
    response = post(client, token_factory(), report(uuid4()))
    assert response.status_code == 503
    assert not response.content
    assert "acs_bounce_unavailable" in bounce_logs.messages
    assert PRIVATE not in bounce_logs.text
    assert RECIPIENT not in bounce_logs.text


# rule: BR-NOTIF-007
@pytest.mark.django_db
def test_batch_keeps_valid_bounce_when_another_report_is_malformed(
    client, token_factory, sent_log
):
    valid = report(sent_log.provider_message_id)
    invalid = report("invalid-id")
    assert post(client, token_factory(), valid, invalid).status_code == 204
    sent_log.refresh_from_db()
    assert sent_log.bounced_at is not None


# rule: BR-NOTIF-008
@pytest.mark.django_db
def test_batch_checks_every_topic_before_recording_any_bounce(
    client, token_factory, sent_log
):
    valid = report(sent_log.provider_message_id)
    untrusted = report(uuid4(), topic="other-topic")
    assert post(client, token_factory(), valid, untrusted).status_code == 403
    sent_log.refresh_from_db()
    assert sent_log.bounced_at is None


# rule: BR-NOTIF-007
@pytest.mark.parametrize(
    "recipient", ["private\x00@example.test", "private\ud800@example.test"]
)
def test_report_refuses_recipients_postgres_cannot_query(
    client, token_factory, bounce_logs, recipient
):
    response = post(client, token_factory(), report(uuid4(), recipient=recipient))
    assert response.status_code == 400
    records = [r for r in bounce_logs.records if r.name == "iris.notifications"]
    assert [record.getMessage() for record in records] == ["acs_event_invalid"]
    assert "private" not in bounce_logs.text
