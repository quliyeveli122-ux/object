"""Celery application + beat schedule for the scraper.

The scraper runs every 3 hours via ``CELERY_BEAT_SCHEDULE``. In addition,
``worker_ready`` triggers one immediate run when the worker boots, so a
restart doesn't make you wait up to 3 hours for the first email.
"""
from __future__ import annotations

import logging
import os
from datetime import timedelta

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "estate_scraper.settings")

logger = logging.getLogger(__name__)

app = Celery("estate_scraper")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "scrape-bina-every-3-hours": {
        "task": "scraper.tasks.scrape_and_email",
        "schedule": timedelta(hours=3),
    },
}


@worker_ready.connect
def _kick_off_initial_scrape(sender, **kwargs) -> None:
    """Run one scrape as soon as the worker is up and accepting tasks.

    Uses a small ``countdown`` so the worker has time to fully register
    before the task is dispatched. ``apply_async`` (rather than calling
    the function directly) ensures the work happens inside the worker
    pool, not blocking the ``worker_ready`` signal handler itself.

    Set ``RUN_ON_STARTUP=false`` in the env to disable this behaviour.
    """
    from django.conf import settings

    if not getattr(settings, "RUN_ON_STARTUP", True):
        logger.info("RUN_ON_STARTUP is false — skipping startup scrape.")
        return

    logger.info("Worker is ready; queueing an immediate scrape.")
    app.send_task("scraper.tasks.scrape_and_email", countdown=5)


@app.task(bind=True)
def debug_task(self) -> None:  # pragma: no cover - debugging helper
    print(f"Request: {self.request!r}")
