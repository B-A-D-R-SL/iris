# AI contribution: 50% or more AI-generated
"""Recover abandoned jobs when the shared staging worker is forcibly terminated."""

import logging

from asgiref.sync import sync_to_async
from procrastinate import JobContext
from procrastinate.contrib.django import app
from procrastinate.exceptions import UniqueViolation
from procrastinate.jobs import Job, Status
from procrastinate.manager import JobManager

from modules.notifications import services as notifications
from modules.reservations.tasks import TASK_NAME as PICKUP_EXPIRY_TASK_NAME

logger = logging.getLogger("iris.deployment")


class StalledJobRecoveryError(RuntimeError):
    """Queue internals and email payloads must not escape recovery diagnostics."""


async def _retry_stalled_job(manager: JobManager, job: Job) -> None:
    try:
        await manager.retry_job(job)
    except UniqueViolation as exc:
        if (
            job.task_name != PICKUP_EXPIRY_TASK_NAME
            or exc.queueing_lock != PICKUP_EXPIRY_TASK_NAME
        ):
            raise
        # The waiting sweep covers the same backlog. Release the execution lock
        # held by the interrupted sweep so the waiting one can run.
        await manager.finish_job(job, status=Status.FAILED, delete_job=False)


# Infrastructure heartbeat recovery cadence, not a notification retry RuleSet.
@app.periodic(cron="*/10 * * * *")
@app.task(
    name="iris.recover_stalled_jobs",
    queue="maintenance",
    queueing_lock="iris.recover_stalled_jobs",
    pass_context=True,
)
async def recover_stalled_jobs(context: JobContext, timestamp: int) -> None:
    """Use dead-worker heartbeats; never infer abandonment from job duration."""
    try:
        manager = context.app.job_manager
        for job in await manager.get_stalled_jobs():
            if job.task_name == "notifications.send_household_status_email":
                # Legacy payloads have no EmailLog to reconcile; avoid blind resends.
                await manager.finish_job(job, status=Status.FAILED, delete_job=False)
            else:
                if job.task_name == "notifications.send_email":
                    await sync_to_async(notifications.fail_interrupted_delivery)(
                        job.task_kwargs.get("email_log_id")
                    )
                await _retry_stalled_job(manager, job)
            logger.info(
                "stalled_job_recovered", extra={"event": "stalled_job_recovered"}
            )
    except Exception:  # noqa: BLE001 - queue errors can contain private task payloads.
        logger.error(
            "stalled_job_recovery_failed",
            extra={"event": "stalled_job_recovery_failed"},
        )
        raise StalledJobRecoveryError("stalled_job_recovery_failed") from None
