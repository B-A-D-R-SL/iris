# AI contribution: 50% or more AI-generated
"""US-46: scheduled no-shows and listing closure against PostgreSQL."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from asgiref.sync import async_to_sync
from django.core.management import call_command
from django.db import OperationalError, connection, transaction
from django.utils import timezone
from procrastinate.contrib.django import app
from procrastinate.jobs import Status
from procrastinate.periodic import PeriodicDeferrer, PeriodicRegistry
from rest_framework.test import APIClient

from modules.listings.models import Listing, ListingStatus
from modules.listings.tests.factories import ListingFactory
from modules.reservations import services
from modules.reservations.models import Reservation, ReservationStatus
from modules.reservations.tests.factories import ReservationFactory, approved_household

NOW = datetime(2026, 12, 13, 17, tzinfo=UTC)
PAST = NOW - timedelta(minutes=1)
TASK_NAME = "reservations.close_expired_pickups"
CLEANUP_TASK_NAME = "reservations.cleanup_pickup_expiry_jobs"
EXPIRY_QUEUE = "reservation-expiry"
TEST_QUEUE = "test-reservation-expiry"


def _listing_ending_at(pickup_end: datetime, **fields: Any) -> Listing:
    return cast(
        Listing,
        ListingFactory(
            pickup_start=pickup_end - timedelta(hours=1),
            pickup_end=pickup_end,
            **fields,
        ),
    )


@pytest.mark.parametrize(
    ("task_name", "cron"),
    [(TASK_NAME, "*/15 * * * *"), (CLEANUP_TASK_NAME, "0 3 * * *")],
)
def test_worker_discovers_expiry_jobs_on_their_schedules(
    task_name: str, cron: str
) -> None:
    scheduled = [
        entry
        for entry in app.periodic_registry.periodic_tasks.values()
        if entry.task.name == task_name
    ]
    assert len(scheduled) == 1
    assert scheduled[0].cron == cron
    assert scheduled[0].task.queue == EXPIRY_QUEUE


@pytest.mark.django_db(transaction=True)
def test_consecutive_periodic_ticks_keep_one_expiry_sweep_waiting(
    track_queue_job: Callable[[int], int],
) -> None:
    registered = app.periodic_registry.periodic_tasks[TASK_NAME, ""]
    queue = f"expiry-test-{uuid4().hex[:16]}"
    registry = PeriodicRegistry()
    registry.register_task(
        task=registered.task,
        cron=registered.cron,
        periodic_id=queue,
        configure_kwargs={**registered.configure_kwargs, "queue": queue},
    )
    schedule = registry.periodic_tasks[TASK_NAME, queue]
    first_tick = int(NOW.timestamp())
    deferrer = PeriodicDeferrer(registry=registry)

    try:
        async_to_sync(deferrer.defer_jobs)(
            [(schedule, first_tick), (schedule, first_tick + 900)]
        )
    finally:
        jobs = list(app.job_manager.list_jobs(queue=queue))
        for job in jobs:
            if job.id is not None:
                track_queue_job(job.id)

    assert [Status(job.status) for job in jobs] == [Status.TODO]


@pytest.mark.django_db(transaction=True)
def test_worker_closes_expired_pickups_and_history_shows_no_show(
    monkeypatch: pytest.MonkeyPatch,
    track_queue_job: Callable[[int], int],
) -> None:
    monkeypatch.setattr(timezone, "now", lambda: NOW)
    # This test owns one explicitly deferred job. Exercise periodic deferral separately.
    monkeypatch.setattr(app.periodic_registry, "periodic_tasks", {})
    household = approved_household(NOW)
    listing = _listing_ending_at(PAST, quantity_reserved=1)
    empty_listing = _listing_ending_at(PAST)
    reservation = cast(
        Reservation,
        ReservationFactory(
            household=household, made_by=household.holder, listing=listing
        ),
    )

    # A late worker sweeps through its current time, even for an older tick.
    job_id = track_queue_job(
        app.tasks[TASK_NAME]
        .configure(queue=TEST_QUEUE)
        .defer(timestamp=int((NOW - timedelta(hours=1)).timestamp()))
    )
    call_command("procrastinate", "worker", f"--queues={TEST_QUEUE}", "--one-shot")

    assert (
        async_to_sync(app.job_manager.get_job_status_async)(job_id) == Status.SUCCEEDED
    )
    listing.refresh_from_db()
    empty_listing.refresh_from_db()
    reservation.refresh_from_db()
    assert listing.status == empty_listing.status == ListingStatus.CLOSED
    assert listing.quantity_reserved == 1
    assert reservation.status == ReservationStatus.NO_SHOW

    client = APIClient()
    client.force_login(household.holder)
    response = client.get("/api/reservations/me/", {"status": "no_show"})
    assert response.status_code == 200
    (entry,) = response.json()["results"]
    assert (entry["id"], entry["status"], entry["upcoming"], entry["pickup_code"]) == (
        str(reservation.pk),
        "no_show",
        False,
        None,
    )


@pytest.mark.django_db
@pytest.mark.parametrize("pickup_end", [NOW, NOW + timedelta(seconds=1)])
def test_expiry_keeps_pickup_open_at_the_deadline_or_before(
    pickup_end: datetime,
) -> None:
    # rule: BR-RES-002 includes confirmation at the exact end instant.
    listing = _listing_ending_at(pickup_end)
    reservation = cast(Reservation, ReservationFactory(listing=listing))

    assert services.close_expired_pickups(now=NOW) == (0, 0)
    listing.refresh_from_db()
    reservation.refresh_from_db()
    assert listing.status == ListingStatus.PUBLISHED
    assert reservation.status == ReservationStatus.RESERVED


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status",
    [
        ReservationStatus.PICKED_UP,
        ReservationStatus.CANCELLED,
        ReservationStatus.CANCELLED_BY_STORE,
        ReservationStatus.NO_SHOW,
    ],
)
def test_expiry_closes_listing_and_preserves_terminal_reservation(status: str) -> None:
    listing = _listing_ending_at(PAST)
    reservation = cast(Reservation, ReservationFactory(listing=listing, status=status))
    updated_at = reservation.updated_at

    assert services.close_expired_pickups(now=NOW) == (0, 1)
    listing.refresh_from_db()
    reservation.refresh_from_db()
    assert listing.status == ListingStatus.CLOSED
    assert listing.updated_at == NOW
    assert reservation.status == status
    assert reservation.updated_at == updated_at


@pytest.mark.django_db
def test_expiry_catches_reserved_claim_on_previously_closed_listing_once() -> None:
    listing = _listing_ending_at(PAST, status=ListingStatus.CLOSED)
    cancelled = _listing_ending_at(PAST, status=ListingStatus.CANCELLED)
    reservation = cast(Reservation, ReservationFactory(listing=listing))

    assert services.close_expired_pickups(now=NOW) == (1, 0)
    assert services.close_expired_pickups(now=NOW + timedelta(minutes=15)) == (0, 0)
    reservation.refresh_from_db()
    cancelled.refresh_from_db()
    assert reservation.status == ReservationStatus.NO_SHOW
    assert reservation.updated_at == NOW
    assert cancelled.status == ListingStatus.CANCELLED


@pytest.mark.django_db
def test_expiry_rolls_back_listing_closure_if_reservation_update_fails() -> None:
    listing = _listing_ending_at(PAST)
    reservation = cast(Reservation, ReservationFactory(listing=listing))

    def fail_reservation_update(execute, sql, params, many, context):
        if sql.startswith('UPDATE "reservations_reservation"'):
            raise OperationalError("simulated no-show write failure")
        return execute(sql, params, many, context)

    with (
        connection.execute_wrapper(fail_reservation_update),
        pytest.raises(OperationalError, match="simulated no-show write failure"),
    ):
        services.close_expired_pickups(now=NOW)

    listing.refresh_from_db()
    reservation.refresh_from_db()
    assert listing.status == ListingStatus.PUBLISHED
    assert reservation.status == ReservationStatus.RESERVED
    assert services.close_expired_pickups(now=NOW) == (1, 1)


@pytest.mark.django_db(transaction=True)
def test_expiry_commits_a_bounded_batch_before_retrying_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(services, "PICKUP_EXPIRY_BATCH_SIZE", 2)
    for _ in range(3):
        ReservationFactory(listing=_listing_ending_at(PAST))
    reservation_updates = 0

    def fail_second_reservation_update(execute, sql, params, many, context):
        nonlocal reservation_updates
        if sql.startswith('UPDATE "reservations_reservation"'):
            reservation_updates += 1
            if reservation_updates == 2:
                raise OperationalError("simulated failure in the second batch")
        return execute(sql, params, many, context)

    with (
        connection.execute_wrapper(fail_second_reservation_update),
        pytest.raises(OperationalError, match="simulated failure in the second batch"),
    ):
        services.close_expired_pickups(now=NOW)

    assert Listing.objects.filter(status=ListingStatus.CLOSED).count() == 2
    assert Reservation.objects.filter(status=ReservationStatus.NO_SHOW).count() == 2
    assert services.close_expired_pickups(now=NOW) == (1, 1)


@pytest.mark.django_db
@pytest.mark.parametrize(("listing_count", "claims_per_listing"), [(1, 3), (3, 0)])
def test_expiry_drains_backlog_when_only_one_batch_limit_is_reached(
    monkeypatch: pytest.MonkeyPatch, listing_count: int, claims_per_listing: int
) -> None:
    monkeypatch.setattr(services, "PICKUP_EXPIRY_BATCH_SIZE", 2)
    for _ in range(listing_count):
        listing = _listing_ending_at(PAST)
        ReservationFactory.create_batch(claims_per_listing, listing=listing)

    assert services.close_expired_pickups(now=NOW) == (
        listing_count * claims_per_listing,
        listing_count,
    )


def _close_pickups_on_separate_connection(now: datetime) -> tuple[int, int]:
    try:
        return services.close_expired_pickups(now=now)
    finally:
        connection.close()


@pytest.mark.django_db(transaction=True)
def test_expiry_skips_busy_listing_and_catches_it_on_next_sweep() -> None:
    busy = _listing_ending_at(PAST)
    available = _listing_ending_at(PAST)
    ReservationFactory(listing=busy)
    ReservationFactory(listing=available)

    with ThreadPoolExecutor(max_workers=1) as worker, transaction.atomic():
        Listing.objects.select_for_update().get(pk=busy.pk)
        result = worker.submit(_close_pickups_on_separate_connection, NOW)
        assert result.result(timeout=10) == (1, 1)

    busy.refresh_from_db()
    available.refresh_from_db()
    assert busy.status == ListingStatus.PUBLISHED
    assert available.status == ListingStatus.CLOSED
    assert services.close_expired_pickups(now=NOW + timedelta(minutes=15)) == (1, 1)


@pytest.mark.django_db(transaction=True)
def test_expiry_preserves_confirmation_that_commits_while_sweep_is_running(
    pickup_case: SimpleNamespace,
    make_reservation: Callable[..., Reservation],
) -> None:
    reservation = make_reservation()
    pickup_end = pickup_case.listing.pickup_end

    with ThreadPoolExecutor(max_workers=1) as worker, transaction.atomic():
        services.confirm_pickup(reservation.pk, pickup_case.staff, now=pickup_end)
        result = worker.submit(
            _close_pickups_on_separate_connection, pickup_end + timedelta(seconds=1)
        )
        no_shows, _ = result.result(timeout=10)

    assert no_shows == 0
    reservation.refresh_from_db()
    pickup_case.listing.refresh_from_db()
    assert reservation.status == ReservationStatus.PICKED_UP
    assert reservation.picked_up_at == pickup_end
    assert pickup_case.listing.status == ListingStatus.CLOSED


@pytest.mark.django_db(transaction=True)
def test_expiry_cleanup_keeps_recent_active_and_other_queue_jobs(
    track_queue_job: Callable[[int], int],
) -> None:
    task = app.tasks[TASK_NAME]

    def defer(label: str, *, queue: str = EXPIRY_QUEUE) -> int:
        job = task.configure(queue=queue, queueing_lock=f"{TEST_QUEUE}/{label}")
        return track_queue_job(job.defer(timestamp=0))

    old_expiry_job = defer("old-succeeded")
    old_failed_job = defer("old-failed")
    old_pending_job = defer("old-pending")
    recent_expiry_job = defer("recent-failed")
    other_queue_job = defer("other-queue", queue="maintenance")

    finish = async_to_sync(app.job_manager.finish_job_by_id_async)
    finish(job_id=old_expiry_job, status=Status.SUCCEEDED, delete_job=False)
    finish(job_id=old_failed_job, status=Status.FAILED, delete_job=False)
    finish(job_id=recent_expiry_job, status=Status.FAILED, delete_job=False)
    finish(job_id=other_queue_job, status=Status.SUCCEEDED, delete_job=False)
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE procrastinate_events SET at = %s WHERE job_id = ANY(%s)",
            [
                timezone.now() - timedelta(days=8),
                [old_expiry_job, old_failed_job, old_pending_job, other_queue_job],
            ],
        )

    app.tasks[CLEANUP_TASK_NAME](timestamp=0)

    remaining = {job.id for job in app.job_manager.list_jobs()}
    assert not remaining.intersection({old_expiry_job, old_failed_job})
    assert {old_pending_job, recent_expiry_job, other_queue_job} <= remaining
