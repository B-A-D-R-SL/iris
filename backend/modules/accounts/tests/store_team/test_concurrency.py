# AI contribution: 50% or more AI-generated
"""BR-TEAM-003: two managers cannot issue competing live links for one store."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import UUID

import pytest
from django.db import close_old_connections, connection
from rest_framework.test import APIClient

from modules.accounts.models import Invitation, User
from modules.accounts.tests.store_team.helpers import INVITE, URL, make_user
from modules.audit.models import AuditEvent
from modules.notifications.models import EmailLog

pytestmark = pytest.mark.django_db(transaction=True)


def competing_invitation(
    manager_id: UUID, email: str, gate: Barrier
) -> tuple[int, dict[str, Any]]:
    """Use independent real database connections with bounded lock waits."""
    close_old_connections()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET lock_timeout = '5s'")
        client = APIClient(HTTP_ACCEPT_LANGUAGE="en")
        client.force_authenticate(User.objects.get(pk=manager_id))
        gate.wait(timeout=10)
        response = client.post(URL, INVITE | {"email": email}, format="json")
        return response.status_code, response.json()
    finally:
        connection.close()


# rule: BR-TEAM-003
def test_concurrent_managers_create_one_invitation_for_the_normalized_email(
    team: Any, email_jobs: list[dict[str, Any]]
) -> None:
    colleague = make_user(role="store_manager", store=team.store)
    gate = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(
            competing_invitation, team.manager.pk, INVITE["email"], gate
        )
        second = workers.submit(
            competing_invitation,
            colleague.pk,
            "  " + INVITE["email"].upper() + "  ",
            gate,
        )
        outcomes = [first.result(timeout=15), second.result(timeout=15)]
    assert sorted(status for status, _ in outcomes) == [201, 409]
    assert (
        next(body for status, body in outcomes if status == 409)["code"]
        == "invitation_pending"
    )
    invitation = Invitation.objects.get()
    assert invitation.email == INVITE["email"] and invitation.store_id == team.store.pk
    assert EmailLog.objects.count() == 1 and len(email_jobs) == 1
    event = AuditEvent.objects.get(action="invite", target_type="invitation")
    assert event.target_id == str(invitation.pk) and event.metadata == {
        "role": "store_staff"
    }
