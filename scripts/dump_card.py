"""Dump the inner HTML of the first .item-card so we can derive child selectors."""
from __future__ import annotations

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

        info = page.evaluate(
            r"""() => {
                const cards = Array.from(document.querySelectorAll('.item-card'));
                if (!cards.length) return { error: 'no cards' };
                const sample = cards[0];
                // Walk the card, printing tag/class/textContent for each descendant
                // up to a sensible depth.
                const rows = [];
                const walk = (el, depth) => {
                    if (depth > 8) return;
                    const text = (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 100);
                    const cls = (el.getAttribute && el.getAttribute('class')) || '';
                    const href = el.getAttribute && el.getAttribute('href') || '';
                    rows.push({
                        depth,
                        tag: el.tagName.toLowerCase(),
                        cls: cls.slice(0, 120),
                        href: href.slice(0, 80),
                        text,
                    });
                    for (const child of el.children) walk(child, depth + 1);
                };
                walk(sample, 0);
                return { count: cards.length, outerHTMLLength: sample.outerHTML.length, rows };
            }"""
        )
        browser.close()

    if "error" in info:
        print("ERROR:", info["error"])
        return
    print(f"Total cards: {info['count']}  | first card outerHTML len: {info['outerHTMLLength']}")
    print("-" * 100)
    print(f"{'depth':<5} {'tag':<8} {'class':<60} {'href':<25} text")
    print("-" * 100)
    for r in info["rows"]:
        indent = " " * r["depth"]
        print(
            f"{r['depth']:<5} {indent}{r['tag']:<8} {r['cls']:<60} {r['href']:<25} {r['text']}"
        )


if __name__ == "__main__":
    main()
