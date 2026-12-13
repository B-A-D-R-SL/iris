# AI contribution: 50% or more AI-generated
"""Delivery outcomes shared by enqueueing, transport and retry checks."""

QUEUE_UNAVAILABLE = "queue_unavailable"
RECIPIENT_INVALID = "email_recipient_invalid"
CONFIGURATION_INVALID = "email_configuration_invalid"
RULES_UNAVAILABLE = "notification_rules_unavailable"
DELIVERY_OUTCOME_UNKNOWN = "delivery_outcome_unknown"

PRE_TRANSPORT_ERRORS = frozenset(
    {QUEUE_UNAVAILABLE, RECIPIENT_INVALID, CONFIGURATION_INVALID, RULES_UNAVAILABLE}
)
