"""End-to-end pipeline: scrape → filter (3h window + dedup) → Excel → email.

Both the Celery task and the ``run_scrape`` management command call
:func:`run_pipeline` so the behaviour is identical regardless of how the
run is triggered.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

from django.conf import settings
from django.utils import timezone

from .exporter import export_to_excel
from .mailer import send_report
from .models import SeenListing
from .scraper import Listing, scrape_bina

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PipelineResult:
    scraped_at: datetime
    url: str
    parsed_count: int
    fresh_count: int
    file: Path | None
    email_sent: bool
    recipients: list[str]

    def as_dict(self) -> dict:
        return {
            "scraped_at": self.scraped_at.isoformat(),
            "url": self.url,
            "parsed_count": self.parsed_count,
            "fresh_count": self.fresh_count,
            "file": str(self.file) if self.file else None,
            "email_sent": self.email_sent,
            "recipients": self.recipients,
        }


def _make_aware(dt: datetime) -> datetime:
    """Attach the project timezone to a naive datetime."""
    if timezone.is_aware(dt):
        return dt
    return timezone.make_aware(dt, timezone.get_current_timezone())


def _filter_fresh(
    listings: Iterable[Listing],
    *,
    scraped_at: datetime,
    window_hours: int,
    seen_urls: set[str],
) -> list[Listing]:
    """Keep only listings posted within the window AND never reported before.

    Sort the result by price ascending; rows with no parsed price go to
    the bottom so the recipient sees the cheapest first.
    """
    window_start = scraped_at - timedelta(hours=window_hours)
    fresh: list[Listing] = []
    for listing in listings:
        if not listing.url:
            continue
        if listing.url in seen_urls:
            continue
        if listing.posted_at is None:
            # No reliable posted_at → can't prove it's inside the window. Skip.
            continue
        posted_aware = _make_aware(listing.posted_at)
        if posted_aware < window_start:
            continue
        fresh.append(listing)

    fresh.sort(
        key=lambda l: (l.price_azn is None, l.price_azn if l.price_azn is not None else 0.0)
    )
    return fresh


def _mark_seen(listings: Iterable[Listing]) -> None:
    """Upsert each listing into the SeenListing table."""
    for listing in listings:
        if not listing.url:
            continue
        posted = _make_aware(listing.posted_at) if listing.posted_at else None
        SeenListing.objects.update_or_create(
            url=listing.url,
            defaults={
                "title": listing.title[:512],
                "location": listing.location[:255],
                "price_azn": listing.price_azn,
                "area_m2": listing.area_m2,
                "posted_at": posted,
            },
        )


def run_pipeline(*, url: str | None = None, send_email: bool = True) -> PipelineResult:
    """Run the full pipeline once.

    Returns a :class:`PipelineResult` describing what happened. Raises
    only on unrecoverable failures (scrape failed entirely, SMTP refused
    the connection, etc.) — empty windows are *not* an error.
    """
    scraped_at = timezone.localtime()
    target_url = url or settings.BINA_URL
    window_hours = settings.WINDOW_HOURS

    listings = scrape_bina(target_url, timeout_ms=settings.PAGE_TIMEOUT_MS)
    parsed_count = len(listings)

    seen_urls = set(
        SeenListing.objects.filter(url__in=[l.url for l in listings if l.url]).values_list(
            "url", flat=True
        )
    )
    fresh = _filter_fresh(
        listings,
        scraped_at=scraped_at,
        window_hours=window_hours,
        seen_urls=seen_urls,
    )
    logger.info(
        "Parsed %d / fresh in %dh window after dedup: %d",
        parsed_count,
        window_hours,
        len(fresh),
    )

    if not fresh and not settings.SEND_ON_EMPTY:
        logger.info("No fresh listings and SEND_ON_EMPTY=False; skipping email.")
        return PipelineResult(
            scraped_at=scraped_at,
            url=target_url,
            parsed_count=parsed_count,
            fresh_count=0,
            file=None,
            email_sent=False,
            recipients=list(settings.EMAIL_RECIPIENTS),
        )

    output_path = export_to_excel(
        fresh,
        output_dir=settings.OUTPUT_DIR,
        source_url=target_url,
        scraped_at=scraped_at,
        window_hours=window_hours,
        total_parsed=parsed_count,
    )

    email_sent = False
    if send_email:
        send_report(
            attachment=output_path,
            recipients=settings.EMAIL_RECIPIENTS,
            gmail_user=settings.GMAIL_USER,
            gmail_app_password=settings.GMAIL_APP_PASSWORD,
            from_name=settings.EMAIL_FROM_NAME,
            source_url=target_url,
            window_hours=window_hours,
            new_count=len(fresh),
            parsed_count=parsed_count,
        )
        email_sent = True

    # Only mark fresh (= reported) listings as seen. If we'd marked every
    # parsed card we'd lose the ability to surface previously-out-of-window
    # listings should the operator widen WINDOW_HOURS later.
    _mark_seen(fresh)

    return PipelineResult(
        scraped_at=scraped_at,
        url=target_url,
        parsed_count=parsed_count,
        fresh_count=len(fresh),
        file=output_path,
        email_sent=email_sent,
        recipients=list(settings.EMAIL_RECIPIENTS),
    )
