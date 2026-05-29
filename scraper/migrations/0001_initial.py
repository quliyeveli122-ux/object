"""Initial migration: SeenListing dedup table.

Kept hand-written so a fresh clone can just run ``python manage.py migrate``
without a separate ``makemigrations`` step.
"""
from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies: list = []

    operations = [
        migrations.CreateModel(
            name="SeenListing",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("url", models.URLField(max_length=1024, unique=True)),
                ("title", models.CharField(blank=True, max_length=512)),
                ("location", models.CharField(blank=True, max_length=255)),
                ("price_azn", models.FloatField(blank=True, null=True)),
                ("area_m2", models.FloatField(blank=True, null=True)),
                ("posted_at", models.DateTimeField(blank=True, null=True)),
                ("first_seen", models.DateTimeField(auto_now_add=True)),
                ("last_seen", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("-first_seen",),
            },
        ),
        migrations.AddIndex(
            model_name="seenlisting",
            index=models.Index(
                fields=["posted_at"], name="scraper_see_posted__d6f7d8_idx"
            ),
        ),
    ]
