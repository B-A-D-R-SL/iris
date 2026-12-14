# AI contribution: 50% or more AI-generated
"""Real store accounts and invitation delivery, with only queue transport faked."""

from types import SimpleNamespace
from typing import Any

import pytest
from rest_framework.test import APIClient

from modules.accounts.queries import UserRole
from modules.accounts.tests.store_team.helpers import make_store, make_user
from modules.notifications.tasks import send_email


@pytest.fixture
def team(invitation_rule: Any, notification_rules: Any, settings: Any) -> Any:
    settings.PUBLIC_APP_ORIGIN = "https://iris.example.test"
    store = make_store()
    manager = make_user(
        role=UserRole.STORE_MANAGER, store=store, preferred_language="en"
    )
    client = APIClient(HTTP_ACCEPT_LANGUAGE="en")
    client.force_authenticate(manager)
    return SimpleNamespace(store=store, manager=manager, client=client)


@pytest.fixture
def email_jobs(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Keep service/database/rendering real while capturing after-commit jobs."""
    jobs: list[dict[str, Any]] = []
    monkeypatch.setattr(send_email, "configure", lambda **kwargs: send_email)
    monkeypatch.setattr(send_email, "defer", lambda **kwargs: jobs.append(kwargs))
    return jobs
