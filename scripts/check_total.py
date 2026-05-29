"""Stress-scroll the listings page and look for a total-count marker."""
from __future__ import annotations

import re

from playwright.sync_api import sync_playwright

URL = "https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false"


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

        last = -1
        stable = 0
        for i in range(50):
            cnt = int(page.evaluate("() => document.querySelectorAll('.item-card').length"))
            print(f"scroll {i+1:>2}: cards={cnt}")
            if cnt == last:
                stable += 1
                if stable >= 5:
                    print("→ count stable for 5 scrolls; presumably the full set.")
                    break
            else:
                stable = 0
                last = cnt
            page.mouse.wheel(0, page.evaluate("() => document.body.scrollHeight"))
            page.wait_for_timeout(1000)

        text = page.evaluate("() => document.body.innerText")
        candidates = re.findall(r"(\d[\d ,]*)\s*(?:elan|nəticə|listing|result)", text, flags=re.IGNORECASE)
        print(f"\nPossible 'X elan/results' markers on the page: {candidates}")
        body_lines = [l for l in text.splitlines() if "elan" in l.lower() or "nəticə" in l.lower()][:8]
        print("Lines containing 'elan' or 'nəticə':")
        for line in body_lines:
            print(f"  {line.strip()[:120]}")

        browser.close()


if __name__ == "__main__":
    main()
