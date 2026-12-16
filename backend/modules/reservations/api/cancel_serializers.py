# AI contribution: 50% or more AI-generated
"""HTTP type for a cancelled reservation (US-43)."""

from rest_framework import serializers

from modules.reservations.models import ReservationStatus


class CancelledReservationSerializer(serializers.Serializer):
    """The reservation after cancelling; its pickup code is no longer usable."""

    id = serializers.UUIDField(read_only=True)
    status = serializers.ChoiceField(choices=ReservationStatus.choices, read_only=True)
    late_cancel = serializers.BooleanField(
        read_only=True,
        help_text="True when it was cancelled during the pickup window. No strike.",
    )
