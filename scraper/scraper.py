"""Scrape page 1 of a bina.az category URL using headless Chromium.

bina.az is a Next.js SPA whose styled-component class names (``sc-xxx yyy``)
change on every build. The only stable hooks in the listing-card DOM are:

  ``.item-card``       – the card wrapper (one per listing)
  ``a[href^="/items/"]`` – the link to the detail page
  ``.price-container`` – the price (currency is an inline SVG, not text)

Inside each card, immediately after the price block, there are three
sibling ``<span>`` elements in this fixed order:

  span[0]  →  district          e.g. ``"Biləcəri q."``
  span[1]  →  area               e.g. ``"15 m²"``
  span[2]  →  city + posted_at   e.g. ``"Bakı, dünən 14:35"``

We do the DOM traversal in one ``page.evaluate`` JS call and parse the
returned plain-string dicts in Python, where regex is more pleasant.
"""
from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from urllib.parse import urljoin

from playwright.sync_api import (
    Browser,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

logger = logging.getLogger(__name__)

# Bina.az uses Azerbaijani month names in human-readable dates.
_AZ_MONTHS = {
    "yanvar": 1,
    "fevral": 2,
    "mart": 3,
    "aprel": 4,
    "may": 5,
    "iyun": 6,
    "iyul": 7,
    "avqust": 8,
    "sentyabr": 9,
    "oktyabr": 10,
    "noyabr": 11,
    "dekabr": 12,
}


@dataclass(slots=True)
class Listing:
    """One row of scraped data.

    ``posted_at`` is a *naive* datetime in Asia/Baku local time as parsed
    from the bina.az card. ``price_azn`` for rentals is the monthly rate
    (the page uses a ``/ay`` suffix). ``price_suffix`` preserves it
    (``"/ay"``, ``"/gün"``, or empty for sale prices) so the recipient
    can tell rent from sale at a glance.
    """

    title: str = ""
    price_azn: float | None = None
    price_suffix: str = ""
    area_m2: float | None = None
    location: str = ""
    date_raw: str = ""
    posted_at: datetime | None = None
    url: str = ""
    price_per_m2: float | None = None

    def as_row(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

_NUMBER_RE = re.compile(r"\d[\d\s.,]*")


def _to_float(raw: str | None) -> float | None:
    if not raw:
        return None
    match = _NUMBER_RE.search(raw)
    if not match:
        return None
    cleaned = match.group(0).replace(" ", "").replace("\u00a0", "")
    # Strings like "1.250.000" — drop dots used as thousand separators.
    if cleaned.count(".") > 1:
        cleaned = cleaned.replace(".", "")
    cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_price(text: str) -> tuple[float | None, str]:
    """Return (amount, suffix) for strings like ``"350/ay"`` or ``"1 250 000"``."""
    if not text:
        return None, ""
    amount = _to_float(text)
    suffix_match = re.search(r"/[a-zəüöğçşı]+", text, flags=re.IGNORECASE)
    suffix = suffix_match.group(0).lower() if suffix_match else ""
    return amount, suffix


def _parse_area(text: str) -> float | None:
    match = re.search(r"(\d[\d.,]*)\s*m\s*[²2]", text, flags=re.IGNORECASE)
    return _to_float(match.group(1)) if match else None


def _parse_datetime(raw: str, *, now: datetime | None = None) -> datetime | None:
    """Best-effort parse of bina.az date strings into a naive local ``datetime``.

    Accepts strings like ``"bugün 14:32"``, ``"dünən 09:12"``,
    ``"21 may 2026"`` — and tolerates a leading ``"Bakı, "`` (or any other
    city prefix) by splitting on commas and trying each piece.
    """
    if not raw:
        return None
    now = now or datetime.now()
    today = now.date()

    # The string may include the city as a prefix ("Bakı, dünən 14:35").
    # Try each comma-separated chunk and return the first that parses.
    pieces = [p.strip().lower() for p in raw.split(",") if p.strip()]
    if not pieces:
        return None

    for chunk in pieces:
        time_match = re.search(r"(\d{1,2}):(\d{2})", chunk)
        if time_match:
            hh, mm = int(time_match.group(1)), int(time_match.group(2))
        else:
            hh, mm = 0, 0
        try:
            clock = time(hh, mm)
        except ValueError:
            clock = time(0, 0)

        if chunk.startswith(("bugün", "bugun")):
            return datetime.combine(today, clock)
        if chunk.startswith(("dünən", "dunen")):
            return datetime.combine(today - timedelta(days=1), clock)

        date_match = re.search(r"(\d{1,2})\s+([a-zəüöğçşı]+)\s+(\d{4})", chunk)
        if date_match:
            day = int(date_match.group(1))
            month_name = date_match.group(2)
            year = int(date_match.group(3))
            month = _AZ_MONTHS.get(month_name)
            if month:
                try:
                    return datetime.combine(date(year, month, day), clock)
                except ValueError:
                    return None
    return None


# ---------------------------------------------------------------------------
# JS extraction (one round-trip)
# ---------------------------------------------------------------------------

_JS_EXTRACT = r"""
() => {
    const out = [];
    const cards = document.querySelectorAll('.item-card');
    for (const card of cards) {
        const anchor = card.querySelector('a[href^="/items/"]');
        const url = anchor ? anchor.getAttribute('href') : '';

        const priceEl = card.querySelector('.price-container');
        const priceText = priceEl ? (priceEl.textContent || '').trim() : '';

        // Walk up to the wrapper that also contains the 3 sibling spans
        // (location / area / city+date). Two levels above .price-container.
        let location = '', area = '', cityDate = '';
        if (priceEl) {
            let wrapper = priceEl.parentElement;
            wrapper = wrapper ? wrapper.parentElement : null;
            if (wrapper) {
                const spans = Array.from(wrapper.children)
                    .filter(c => c.tagName === 'SPAN')
                    .map(s => (s.textContent || '').trim())
                    .filter(t => t.length);
                if (spans.length >= 1) location = spans[0];
                if (spans.length >= 2) area = spans[1];
                if (spans.length >= 3) cityDate = spans[2];
            }
        }
        out.push({ url, priceText, location, area, cityDate });
    }
    return out;
}
"""


def _row_to_listing(row: dict[str, str], base_url: str) -> Listing | None:
    href = row.get("url") or ""
    url = urljoin(base_url, href) if href else ""

    price_amount, price_suffix = _parse_price(row.get("priceText", ""))
    area_value = _parse_area(row.get("area", ""))
    district = (row.get("location") or "").strip()
    city_date = (row.get("cityDate") or "").strip()

    # Split city_date → city, date_raw  (e.g. "Bakı, dünən 14:35").
    date_raw = city_date
    city = ""
    if "," in city_date:
        head, _, tail = city_date.partition(",")
        city = head.strip()
        date_raw = tail.strip()

    location_parts = [p for p in (district, city) if p]
    location = ", ".join(location_parts)

    posted_at = _parse_datetime(date_raw)

    title_bits = [row.get("area", "").strip(), location]
    title = " — ".join(b for b in title_bits if b) or "bina.az obyekt"

    price_per_m2 = (
        round(price_amount / area_value, 2)
        if price_amount and area_value
        else None
    )

    if price_amount is None and area_value is None and not url:
        return None

    return Listing(
        title=title,
        price_azn=price_amount,
        price_suffix=price_suffix,
        area_m2=area_value,
        location=location,
        date_raw=date_raw,
        posted_at=posted_at,
        url=url,
        price_per_m2=price_per_m2,
    )


# ---------------------------------------------------------------------------
# Page driver
# ---------------------------------------------------------------------------


def _autoscroll(
    page: Page,
    *,
    max_scrolls: int = 20,
    pause_ms: int = 800,
    stable_threshold: int = 2,
) -> None:
    """Scroll until the ``.item-card`` count stops growing.

    Stopping condition uses the *card count* rather than ``document.body
    .scrollHeight`` because Next.js sometimes grows the height for footer
    / recommendation content even after all real listings have loaded.
    We require ``stable_threshold`` consecutive no-growth scrolls before
    giving up, so a slow network burst doesn't cut us off early.
    """
    last_count = -1
    stable = 0
    for i in range(max_scrolls):
        count = int(
            page.evaluate("() => document.querySelectorAll('.item-card').length")
        )
        if count == last_count:
            stable += 1
            if stable >= stable_threshold:
                logger.info(
                    "Card count stable at %d after %d scrolls", count, i + 1
                )
                break
        else:
            stable = 0
            last_count = count
        page.mouse.wheel(0, page.evaluate("() => document.body.scrollHeight"))
        page.wait_for_timeout(pause_ms)
    else:
        logger.info("Hit max_scrolls=%d (final count=%d)", max_scrolls, last_count)
    page.evaluate("() => window.scrollTo(0, 0)")


def scrape_bina(url: str, timeout_ms: int = 60_000) -> list[Listing]:
    """Scrape page 1 of *url* and return the parsed listings."""
    logger.info("Scraping %s", url)
    listings: list[Listing] = []

    with sync_playwright() as p:
        browser: Browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        try:
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                locale="az-AZ",
                viewport={"width": 1440, "height": 900},
            )
            page = context.new_page()
            page.set_default_timeout(timeout_ms)

            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            try:
                page.wait_for_selector(".item-card", state="attached", timeout=timeout_ms)
            except PlaywrightTimeoutError:
                logger.warning(".item-card never appeared on %s", url)

            _autoscroll(page)

            raw_rows: list[dict[str, str]] = page.evaluate(_JS_EXTRACT) or []
            logger.info("Got %d raw rows from DOM", len(raw_rows))

            # bina.az renders VIP / featured listings twice (once in the
            # promoted strip, once in the main grid). Dedup by URL while
            # preserving first-seen order.
            seen_urls: set[str] = set()
            for row in raw_rows:
                try:
                    listing = _row_to_listing(row, url)
                except Exception:  # noqa: BLE001 — one bad row shouldn't kill the run
                    logger.exception("Failed to parse a row; skipping: %r", row)
                    continue
                if listing is None:
                    continue
                if listing.url and listing.url in seen_urls:
                    continue
                if listing.url:
                    seen_urls.add(listing.url)
                listings.append(listing)
        finally:
            browser.close()

    if not listings:
        raise RuntimeError(
            f"No listings parsed from {url}. The page markup may have changed "
            f"or the page failed to load."
        )

    logger.info("Parsed %d listings from %s", len(listings), url)
    return listings
