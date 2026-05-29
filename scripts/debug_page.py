"""One-off helper to dump the rendered HTML of the target page.

Usage::

    python scripts/debug_page.py [url]

Writes the fully-rendered DOM to ``output/page_dump.html`` so we can
grep for real selectors instead of guessing.
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else (
    "https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false"
)

OUT = Path(__file__).resolve().parent.parent / "output" / "page_dump.html"
OUT.parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        ctx = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="az-AZ",
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle", timeout=60_000)
        page.wait_for_timeout(2000)
        html = page.content()
        OUT.write_text(html, encoding="utf-8")
        print(f"Wrote {len(html):,} chars to {OUT}")
        print(f"Title: {page.title()!r}")
        browser.close()


if __name__ == "__main__":
    main()
