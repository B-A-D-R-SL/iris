# AI contribution: 50% or more AI-generated
"""Failed email metadata is available only to active administrators."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from modules.notifications.models import EmailLog
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db


# rule: BR-NOTIF-006
def test_admin_sees_only_failed_metadata(client, django_user_model):
    admin = django_user_model.objects.create_user("admin@example.test", role="admin")
    failed = EmailLog.objects.create(
        to_email="recipient@example.test",
        template_key="file_approved",
        language="en",
        status="failed",
        error="delivery_failed",
    )
    EmailLog.objects.create(
        to_email="pending@example.test", template_key="other", language="fr"
    )
    client.force_login(admin)
    response = client.get(reverse("failed-email-list"))
    assert response.status_code == 200
    cache_control = {
        directive.strip() for directive in response["Cache-Control"].split(",")
    }
    assert {"private", "no-store"} <= cache_control
    assert response.json()["count"] == 1
    result = response.json()["results"][0]
    assert set(result) == {"id", "to_email", "template_key", "created_at"}
    assert (result["id"], result["to_email"], result["template_key"]) == (
        str(failed.pk),
        "recipient@example.test",
        "file_approved",
    )
    assert "delivery_failed" not in response.content.decode()
    assert client.get(reverse("failed-email-list"), {"page": 2}).status_code == 404


# rule: BR-NOTIF-006
@pytest.mark.parametrize(
    "role", ["beneficiary", "store_staff", "store_manager", "intake_worker"]
)
def test_other_roles_are_denied(client, django_user_model, role):
    store = StoreFactory() if role in {"store_staff", "store_manager"} else None
    user = django_user_model.objects.create_user(
        f"{role}@example.test", role=role, store=store
    )
    client.force_login(user)
    assert client.get(reverse("failed-email-list")).status_code == 403


# rule: BR-NOTIF-006
def test_anonymous_and_inactive_are_denied(client, django_user_model):
    assert client.get(reverse("failed-email-list")).status_code in (401, 403)
    admin = django_user_model.objects.create_user(
        "inactive@example.test", role="admin", is_active=False
    )
    api = APIClient()
    api.force_authenticate(user=admin)
    assert api.get(reverse("failed-email-list")).status_code == 403


# rule: BR-NOTIF-006
def test_paginates_failed_records(client, django_user_model):
    admin = django_user_model.objects.create_user("pages@example.test", role="admin")
    EmailLog.objects.bulk_create(
        [
            EmailLog(
                to_email=f"person{i}@example.test",
                template_key="notice",
                language="en",
                status="failed",
            )
            for i in range(21)
        ]
    )
    client.force_login(admin)
    first = client.get(reverse("failed-email-list")).json()
    second = client.get(reverse("failed-email-list"), {"page": 2}).json()
    assert len(first["results"]) == 20
    assert len(second["results"]) == 1
    assert first["next"] and second["previous"]
    assert {item["id"] for item in first["results"]}.isdisjoint(
        {item["id"] for item in second["results"]}
    )
