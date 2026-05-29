"""Manual entry point for the scrape pipeline.

Useful for local testing without standing up Celery + Redis. Runs the
exact same code path the Celery task does, just synchronously.

Examples::

    # Full pipeline (scrape + Excel + email):
    python manage.py run_scrape

    # Scrape + Excel only, skip the email:
    python manage.py run_scrape --no-email

    # Override the bina.az URL for this run:
    python manage.py run_scrape --url "https://bina.az/baki/kiraye/obyektler?area_to=30"
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from scraper.pipeline import run_pipeline


class Command(BaseCommand):
    help = "Run the bina.az scrape pipeline once and (optionally) email the report."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--url",
            default=None,
            help="Override BINA_URL for this run.",
        )
        parser.add_argument(
            "--no-email",
            action="store_true",
            help="Skip the SMTP step; just produce the .xlsx file.",
        )

    def handle(self, *args, **options) -> None:
        try:
            result = run_pipeline(
                url=options["url"],
                send_email=not options["no_email"],
            )
        except Exception as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.NOTICE(f"URL:     {result.url}"))
        self.stdout.write(self.style.NOTICE(f"Parsed:  {result.parsed_count}"))
        self.stdout.write(self.style.SUCCESS(f"Fresh:   {result.fresh_count}"))
        if result.file:
            self.stdout.write(self.style.SUCCESS(f"File:    {result.file}"))
        else:
            self.stdout.write("File:    (no file written — empty window)")
        if result.email_sent:
            self.stdout.write(
                self.style.SUCCESS(f"Emailed to: {', '.join(result.recipients) or '(none)'}")
            )
        else:
            self.stdout.write("Email:   skipped")
