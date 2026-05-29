"""Render a list of :class:`scraper.scraper.Listing` into an .xlsx file.

The workbook contains two sheets:

* ``New (3h)`` – listings posted in the last ``WINDOW_HOURS`` hours that
                we haven't reported in a previous run, sorted by price asc.
                Rows missing a price sink to the bottom.
* ``Meta``    – source URL, scrape timestamp, window size, row count.

Caller is responsible for filtering / sorting; the exporter just writes
whatever it receives.
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .scraper import Listing

logger = logging.getLogger(__name__)

# (dataclass field, header label, column width). Keep in this order
# because the recipient reads left-to-right and price is what matters most.
COLUMNS: tuple[tuple[str, str, int], ...] = (
    ("title", "Title", 40),
    ("price_azn", "Price (AZN)", 14),
    ("area_m2", "Area (m²)", 12),
    ("price_per_m2", "Price / m²", 12),
    ("location", "Location", 28),
    ("posted_at", "Posted at", 18),
    ("url", "URL", 60),
)

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def _write_data_sheet(wb: Workbook, name: str, listings: list[Listing]) -> None:
    ws = wb.create_sheet(title=name)

    for col_idx, (_, label, width) in enumerate(COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    for row_idx, listing in enumerate(listings, start=2):
        data = listing.as_row()
        for col_idx, (key, _, _) in enumerate(COLUMNS, start=1):
            value = data.get(key)
            ws.cell(row=row_idx, column=col_idx, value=value)

    ws.freeze_panes = "A2"
    if listings:
        ws.auto_filter.ref = ws.dimensions


def _write_meta_sheet(
    wb: Workbook,
    *,
    source_url: str,
    scraped_at: datetime,
    window_hours: int,
    total_parsed: int,
    new_count: int,
) -> None:
    ws = wb.create_sheet(title="Meta")
    rows = [
        ("Source URL", source_url),
        ("Scraped at", scraped_at.isoformat(timespec="seconds")),
        ("Window (hours)", window_hours),
        ("Listings parsed on page 1", total_parsed),
        ("New listings in window (in this file)", new_count),
    ]
    for row_idx, (label, value) in enumerate(rows, start=1):
        ws.cell(row=row_idx, column=1, value=label).font = Font(bold=True)
        ws.cell(row=row_idx, column=2, value=value)
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["B"].width = 60


def export_to_excel(
    listings: list[Listing],
    output_dir: Path,
    *,
    source_url: str,
    scraped_at: datetime,
    window_hours: int,
    total_parsed: int,
) -> Path:
    """Write the workbook and return its path.

    *listings* should already be filtered/sorted by the caller. *total_parsed*
    is the raw count of cards found on the page before filtering, so the Meta
    sheet can show "parsed 47, kept 3 new".
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    filename = f"bina_{scraped_at.strftime('%Y-%m-%d_%H-%M')}.xlsx"
    path = output_dir / filename

    wb = Workbook()
    wb.remove(wb.active)

    _write_data_sheet(wb, f"New ({window_hours}h)", listings)
    _write_meta_sheet(
        wb,
        source_url=source_url,
        scraped_at=scraped_at,
        window_hours=window_hours,
        total_parsed=total_parsed,
        new_count=len(listings),
    )

    wb.save(path)
    logger.info("Wrote %s (%d new listings, %d parsed)", path, len(listings), total_parsed)
    return path
