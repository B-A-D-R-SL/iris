# AI contribution: 50% or more AI-generated
"""US-02 signup tests use real allauth, PostgreSQL and a captured email queue."""

from typing import Any

import pytest
from django.core.cache import cache

from modules.notifications.tasks import send_email


@pytest.fixture(autouse=True)
def reset_cache(db: Any) -> Any:
    """Rate-limit counters live in the shared database cache."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def queued_mail(notification_rules: Any, monkeypatch: Any) -> list[dict[str, Any]]:
    """The jobs queued for the email worker, in order, instead of deferring them."""
    jobs: list[dict[str, Any]] = []
    monkeypatch.setattr(send_email, "configure", lambda **kwargs: send_email)
    monkeypatch.setattr(send_email, "defer", lambda **kwargs: jobs.append(kwargs))
    return jobs
