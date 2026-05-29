"""Probe how bina.az actually paginates.

We load the same filter URL three times: page 1 (no param), with
``?page=2``, and with ``&page=2`` appended, and compare:

  - the count of distinct ``/items/<id>`` URLs
  - the first 5 listing URLs (to see if the result set is different)
  - the visible pagination element, if any
"""
from __future__ import annotations

from playwright.sync_api import sync_playwright

BASE = "https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false"

VARIANTS = {
    "page1 (no param)": BASE,
    "page2 (&page=2)": BASE + "&page=2",
    "page3 (&page=3)": BASE + "&page=3",
}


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

        results = {}
        for label, url in VARIANTS.items():
            print(f"\nLoading: {url}")
            page.goto(url, wait_until="networkidle", timeout=60_000)
            page.wait_for_timeout(2000)
            # Scroll a few times to load everything
            for _ in range(8):
                page.mouse.wheel(0, page.evaluate("() => document.body.scrollHeight"))
                page.wait_for_timeout(600)
            page.evaluate("() => window.scrollTo(0, 0)")

            data = page.evaluate(
                r"""() => {
                    const urls = Array.from(document.querySelectorAll('a[href^="/items/"]'))
                        .map(a => a.getAttribute('href'))
                        .filter(h => /^\/items\/\d+/.test(h));
                    // Deduplicate while preserving order.
                    const seen = new Set();
                    const distinct = [];
                    for (const u of urls) { if (!seen.has(u)) { seen.add(u); distinct.push(u); } }

                    // Pagination markers: look for elements containing typical
                    // pager indicators.
                    const pagerCandidates = Array.from(
                        document.querySelectorAll('a, button, nav, [class*="pag"]')
                    )
                        .filter(el => {
                            const t = (el.textContent || '').trim();
                            return /^\d+$/.test(t) || /next|növbə|növbəti/i.test(t);
                        })
                        .slice(0, 15)
                        .map(el => ({
                            tag: el.tagName.toLowerCase(),
                            cls: (el.className || '').slice(0, 80),
                            href: el.getAttribute && el.getAttribute('href') || '',
                            text: (el.textContent || '').trim().slice(0, 40),
                        }));

                    const url = window.location.href;
                    const title = document.title;
                    return { distinctCount: distinct.length, first5: distinct.slice(0, 5), pagerCandidates, url, title };
                }"""
            )
            results[label] = data
            print(f"  resolved url   : {data['url']}")
            print(f"  page title     : {data['title']}")
            print(f"  distinct items : {data['distinctCount']}")
            print(f"  first 5 hrefs  : {data['first5']}")
            print(f"  pager elements : {len(data['pagerCandidates'])}")
            for pc in data["pagerCandidates"]:
                print(f"    {pc['tag']:<6} text={pc['text']!r:<25} href={pc['href']!r}")

        browser.close()

    print("\n=== Comparison ===")
    p1 = set(results["page1 (no param)"]["first5"])
    p2 = set(results["page2 (&page=2)"]["first5"])
    p3 = set(results["page3 (&page=3)"]["first5"])
    print(f"page1 vs page2 first-5 overlap: {len(p1 & p2)}/5")
    print(f"page1 vs page3 first-5 overlap: {len(p1 & p3)}/5")
    print(f"page2 vs page3 first-5 overlap: {len(p2 & p3)}/5")


if __name__ == "__main__":
    main()
