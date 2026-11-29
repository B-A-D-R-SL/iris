# AI contribution: 50% or more AI-generated
"""US-15 direct checks for ownership, no-op behavior and transaction atomicity."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from modules.accounts import queries as account_queries
from modules.accounts.queries import UserRole
from modules.accounts.tests.factories import UserFactory
from modules.audit.models import AuditEvent
from modules.stores import queries, services
from modules.stores.models import Store
from modules.stores.permissions import manager_store_id
from modules.stores.tests.factories import StoreFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"is_authenticated": False},
        {"is_active": False},
        {"role": "admin"},
        {"role": "store_staff"},
        {"store_id": None},
        {"store_id": "not-a-uuid"},
    ],
)
def test_manager_guard_denies_invalid_accounts(values):
    attributes = {
        "is_authenticated": True,
        "is_active": True,
        "role": "store_manager",
        "store_id": uuid4(),
    }
    attributes.update(values)
    if not values:
        attributes = {}
    with pytest.raises(PermissionDenied):
        manager_store_id(SimpleNamespace(**attributes))


def test_service_does_not_trust_admin_or_staff_caller():
    store = StoreFactory()
    for role in (UserRole.ADMIN, UserRole.STORE_STAFF):
        actor = UserFactory(role=role, store=store)
        with pytest.raises(PermissionDenied):
            services.update_store_profile({"phone": "+15145550123"}, actor)
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


@pytest.mark.parametrize(
    "changes", [{"unknown": 1}, {"name": "Changed"}, {"store_id": uuid4()}]
)
def test_service_also_refuses_unknown_or_protected_fields(changes):
    store = StoreFactory()
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    with pytest.raises(ValidationError):
        services.update_store_profile(changes, manager)
    assert not AuditEvent.objects.exists()


def test_normalized_noop_preserves_timestamp_and_audit():
    store = StoreFactory(email="contact@example.test")
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    timestamp = store.updated_at
    result = services.update_store_profile(
        {"phone": "(514) 555-0100", "email": " CONTACT@EXAMPLE.TEST "}, manager
    )
    assert result.updated_at == timestamp
    services.update_store_profile({}, manager)
    assert not AuditEvent.objects.exists()


def test_invalid_multi_field_update_is_atomic():
    store = StoreFactory()
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    with pytest.raises(ValidationError):
        services.update_store_profile(
            {"phone": "+15145550123", "email": "bad"}, manager
        )
    store.refresh_from_db()
    assert store.phone == "+15145550100" and not AuditEvent.objects.exists()


def test_direct_service_cannot_replace_approval_notes():
    store = StoreFactory()
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)
    with pytest.raises(ValidationError):
        services.update_store_profile({"opening_hours": {"notes": "Changed"}}, manager)


def test_missing_assigned_store_is_absent_on_read_and_not_found_on_write(monkeypatch):
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=StoreFactory())
    manager.store_id = uuid4()
    monkeypatch.setattr(
        account_queries,
        "store_manager_assignment",
        lambda *args, **kwargs: manager.store_id,
    )
    assert queries.manager_store_profile(manager) is None
    with pytest.raises(Store.DoesNotExist):
        services.update_store_profile({"phone": "+15145550123"}, manager)


def test_audit_failure_rolls_back_profile_values(monkeypatch):
    from modules.audit import services as audit_services

    store = StoreFactory()
    manager = UserFactory(role=UserRole.STORE_MANAGER, store=store)

    def reject(*args, **kwargs):
        raise ValidationError("Unavailable audit")

    monkeypatch.setattr(audit_services, "record", reject)
    with pytest.raises(ValidationError):
        services.update_store_profile({"phone": "+15145550123"}, manager)
    store.refresh_from_db()
    assert store.phone == "+15145550100"
