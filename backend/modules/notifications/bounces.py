# AI contribution: 50% or more AI-generated
"""Match verified ACS bounce reports to the original email delivery."""

import logging
from uuid import UUID

from django.utils import timezone

from modules.notifications.models import EmailLog

logger = logging.getLogger("iris.notifications")


def record_bounce(message_id: UUID, recipient: str) -> bool:
    """Return false if a delivery may still be saving its provider receipt."""
    matching_recipient = EmailLog.objects.filter(to_email__iexact=recipient)
    # Check before updating so a concurrent SENDING → SENT cannot fall between
    # an unsuccessful update and the in-flight check.
    in_flight = matching_recipient.filter(status=EmailLog.Status.SENDING).exists()
    delivery = matching_recipient.filter(
        provider_message_id=message_id, status=EmailLog.Status.SENT
    )
    if delivery.filter(bounced_at__isnull=True).update(bounced_at=timezone.now()):
        logger.info("acs_bounce_recorded", extra={"event": "acs_bounce_recorded"})
        return True
    # An already recorded bounce is complete even during another send.
    return not in_flight or delivery.filter(bounced_at__isnull=False).exists()
