# AI contribution: 50% or more AI-generated
"""US-28: nightly expiry of approved household files."""

from datetime import UTC, datetime

from django.utils import timezone
from procrastinate.contrib.django import app

from modules.households import services
from modules.households.domain.expiry import is_nightly_expiry_tick

TASK_NAME = "households.expire_approved_files"
EXPIRY_QUEUE = "household-expiry"


# Procrastinate 3.10 cron uses UTC: Montreal 02:00 is 06:00 or 07:00 UTC.
# The domain check selects one tick, including 03:00 on the spring-forward day.
@app.periodic(cron="0 6,7 * * *")
@app.task(name=TASK_NAME, queue=EXPIRY_QUEUE, retry=3)
def expire_approved_files(timestamp: int) -> None:
    """Use scheduling time for the daily gate and execution time for expiry."""
    if is_nightly_expiry_tick(datetime.fromtimestamp(timestamp, tz=UTC)):
        services.expire_approved_households(at=timezone.now())
