# AI contribution: 50% or more AI-generated
"""US-28: scheduled household expiry, including DST, retries and concurrent edits."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from typing import Any, cast

import pytest
from django.db import connection, transaction
from django.utils import timezone
from procrastinate.contrib.django import app
from procrastinate.periodic import PeriodicDeferrer

from modules.households import services
from modules.households.domain.expiry import is_nightly_expiry_tick
from modules.households.models import Household
from modules.households.tasks import EXPIRY_QUEUE, TASK_NAME, expire_approved_files
from modules.households.tests.factories import HouseholdFactory

NOW = datetime(2026, 12, 10, 7, tzinfo=UTC)


@pytest.mark.parametrize(
    ("day", "hour"),
    [("2026-01-15", 7), ("2026-07-15", 6), ("2026-03-08", 7), ("2026-11-01", 7)],
    ids=["winter", "summer", "spring-skipped-hour", "autumn-repeated-hour"],
)
def test_scheduler_selects_one_montreal_nightly_tick(day: str, hour: int) -> None:
    midnight = datetime.fromisoformat(day).replace(tzinfo=UTC)
    deferrer = PeriodicDeferrer(registry=app.periodic_registry)
    scheduled = [
        tick
        for utc_hour in range(24)
        for task, tick in deferrer.get_previous_tasks(
            at=(midnight + timedelta(hours=utc_hour, seconds=1)).timestamp()
        )
        if task.task.name == TASK_NAME
        and is_nightly_expiry_tick(datetime.fromtimestamp(tick, UTC))
    ]
    assert scheduled == [int((midnight + timedelta(hours=hour)).timestamp())]
    registered = app.periodic_registry.periodic_tasks[TASK_NAME, ""]
    assert registered.task.queue == EXPIRY_QUEUE


def test_nightly_tick_requires_an_aware_instant() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        is_nightly_expiry_tick(NOW.replace(tzinfo=None))


@pytest.mark.parametrize("offset", [-1, 1])
def test_nightly_tick_excludes_adjacent_seconds(offset: int) -> None:
    assert not is_nightly_expiry_tick(NOW + timedelta(seconds=offset))


@pytest.mark.django_db
@pytest.mark.parametrize("status", Household.Status.values)
@pytest.mark.parametrize("offset", [-1, 0, 1, None])
def test_only_expired_approved_files_change(status: str, offset: int | None) -> None:
    expiry = NOW + timedelta(microseconds=offset) if offset is not None else None
    household = cast(Household, HouseholdFactory(status=status, expires_at=expiry))
    before = Household.objects.values().get(pk=household.pk)

    changed = services.expire_approved_households(at=NOW)

    expected = int(status == "approved" and offset is not None and offset <= 0)
    assert changed == expected
    after = Household.objects.values().get(pk=household.pk)
    if expected:
        before["status"] = "renewal_needed"
        before["updated_at"] = NOW
    assert after == before
    assert services.expire_approved_households(at=NOW + timedelta(microseconds=1)) == (
        1 if status == "approved" and offset == 1 else 0
    )


@pytest.mark.django_db
def test_anonymized_file_is_untouched() -> None:
    household = cast(
        Household,
        HouseholdFactory(
            status="approved", expires_at=NOW - timedelta(days=1), anonymized_at=NOW
        ),
    )
    before = Household.objects.values().get(pk=household.pk)
    assert services.expire_approved_households(at=NOW) == 0
    assert Household.objects.values().get(pk=household.pk) == before


def test_expiry_refuses_a_naive_cutoff_before_querying() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        services.expire_approved_households(at=NOW.replace(tzinfo=None))


def test_other_utc_tick_does_not_access_database() -> None:
    expire_approved_files(timestamp=int((NOW - timedelta(hours=1)).timestamp()))


@pytest.mark.django_db
def test_late_job_uses_execution_time_and_can_be_repeated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    later = NOW + timedelta(hours=3)
    monkeypatch.setattr(timezone, "now", lambda: later)
    household = cast(
        Household,
        HouseholdFactory(status="approved", expires_at=NOW + timedelta(hours=1)),
    )

    for _ in range(2):
        expire_approved_files(timestamp=int(NOW.timestamp()))

    household.refresh_from_db()
    assert household.status == "renewal_needed"
    assert household.updated_at == later


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "changes",
    [
        {"expires_at": NOW + timedelta(days=1)},
        {"status": "suspended"},
        {"anonymized_at": NOW},
    ],
    ids=["renewal", "suspension", "anonymization"],
)
def test_expiry_rechecks_a_concurrent_household_update(changes: dict[str, Any]) -> None:
    household = cast(
        Household,
        HouseholdFactory(status="approved", expires_at=NOW - timedelta(days=1)),
    )
    started = Event()
    pause = Event()
    worker_pid: list[int] = []

    def expire() -> int:
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET statement_timeout = '15s'")
                cursor.execute("SELECT pg_backend_pid()")
                worker_pid.append(cursor.fetchone()[0])
            started.set()
            return services.expire_approved_households(at=NOW)
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            Household.objects.select_for_update().get(pk=household.pk)
            future = pool.submit(expire)
            assert started.wait(10)
            for _ in range(500):
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))",
                        [worker_pid[0]],
                    )
                    if cursor.fetchone()[0]:
                        break
                pause.wait(0.02)
            else:
                pytest.fail("Expiry did not wait for the household update")
            Household.objects.filter(pk=household.pk).update(**changes)
        assert future.result(timeout=20) == 0

    household.refresh_from_db()
    assert household.status == changes.get("status", "approved")
    for field, value in changes.items():
        assert getattr(household, field) == value
