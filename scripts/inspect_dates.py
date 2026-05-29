"""Print parsed posted_at + raw date strings for the first 10 listings."""
from __future__ import annotations

import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "estate_scraper.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

from scraper.scraper import scrape_bina  # noqa: E402


def main() -> None:
    listings = scrape_bina(settings.BINA_URL, timeout_ms=settings.PAGE_TIMEOUT_MS)
    print(f"Total parsed: {len(listings)}")
    print(f"Now: {datetime.now().isoformat()}")
    print()
    for i, l in enumerate(listings[:15]):
        print(
            f"{i:>2}  raw={l.date_raw!r:<35}  posted_at={l.posted_at}  "
            f"price={l.price_azn}  area={l.area_m2}  loc={l.location!r}"
        )
    print()
    have_dt = sum(1 for l in listings if l.posted_at is not None)
    print(f"With parsed posted_at: {have_dt}/{len(listings)}")
    counter = Counter()
    for l in listings:
        head = (l.date_raw.split()[0] if l.date_raw else "<empty>").lower()
        counter[head] += 1
    print("Top date prefixes:")
    for k, v in counter.most_common(10):
        print(f"  {k!r:<20}  {v}")


if __name__ == "__main__":
    main()
