# AI contribution: 50% or more AI-generated
"""Share the PostgreSQL-safe recipient snapshot between sends and delivery reports."""

from typing import cast

from modules.notifications.models import EmailLog


def recipient_snapshot(email: object) -> str:
    """Preserve a DB-safe address exactly; an empty failed snapshot means unavailable."""
    limit = cast(int, EmailLog._meta.get_field("to_email").max_length)
    if (
        not isinstance(email, str)
        or len(email) > limit
        or "\x00" in email
        or any("\ud800" <= character <= "\udfff" for character in email)
    ):
        return ""
    return email
