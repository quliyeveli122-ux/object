"""Celery task that runs the scrape pipeline every 3 hours.

The actual work lives in :mod:`scraper.pipeline` so the same code path
runs from the ``run_scrape`` management command too.
"""
from __future__ import annotations

import logging

from celery import shared_task

from .pipeline import run_pipeline

logger = logging.getLogger(__name__)


@shared_task(
    name="scraper.tasks.scrape_and_email",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    retry_kwargs={"max_retries": 2},
)
def scrape_and_email(self) -> dict:
    """Scheduled entry point. Returns a small summary for the result backend."""
    result = run_pipeline()
    summary = result.as_dict()
    logger.info("scrape_and_email finished: %s", summary)
    return summary
