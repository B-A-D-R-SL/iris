# AI contribution: 50% or more AI-generated
"""Match verified ACS bounce reports to the original email delivery."""

from uuid import UUID

from django.db.models.functions import Coalesce
from django.utils import timezone

from modules.notifications.models import EmailLog


def record_bounce(message_id: UUID, recipient: str) -> bool:
    """Return false if a delivery may still be saving its provider receipt."""
    matching_recipient = EmailLog.objects.filter(to_email__iexact=recipient)
    # Check before updating so a concurrent SENDING → SENT cannot fall between
    # an unsuccessful update and the in-flight check.
    in_flight = matching_recipient.filter(status=EmailLog.Status.SENDING).exists()
    matched = matching_recipient.filter(
        provider_message_id=message_id, status=EmailLog.Status.SENT
    ).update(bounced_at=Coalesce("bounced_at", timezone.now()))
    return bool(matched) or not in_flight
