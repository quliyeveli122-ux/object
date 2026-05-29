"""Persistent dedup table.

Each scrape run records the listings it actually emailed. The next run
skips any URL already present here, so recipients never get the same
listing twice — even if our cron drifts and the 3h windows overlap.
"""
from __future__ import annotations

from django.db import models


class SeenListing(models.Model):
    """A listing we've already reported in a previous email."""

    url = models.URLField(max_length=1024, unique=True)
    title = models.CharField(max_length=512, blank=True)
    location = models.CharField(max_length=255, blank=True)
    price_azn = models.FloatField(null=True, blank=True)
    area_m2 = models.FloatField(null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-first_seen",)
        indexes = (models.Index(fields=("posted_at",)),)

    def __str__(self) -> str:  # pragma: no cover - debugging only
        return self.url
