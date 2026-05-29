"""Probe the bina.az page to discover real selectors.

Loads the page in headless Chromium and reports:
  - elements containing the manat sign (likely price tags)
  - their ancestor chain so we can infer the "listing card" wrapper
  - all distinct class names appearing on elements with role/href pattern
    matching a detail page (``/items/<digits>``)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else (
    "https://bina.az/baki/kiraye/obyektler?area_to=25&paid_daily=false"
)


JS_PROBE = r"""
() => {
  const out = {};
  // 1) Anchors that point at a detail page (heuristics: contain /items/ or are inside the main listings region).
  const anchors = Array.from(document.querySelectorAll('a[href]'));
  const hrefCounts = {};
  for (const a of anchors) {
    const m = a.getAttribute('href');
    if (!m) continue;
    if (m.match(/^\/[^\/]+\/\d+/) || m.includes('/items/')) {
      hrefCounts[m.replace(/\d+/g, '<id>').slice(0, 50)] =
        (hrefCounts[m.replace(/\d+/g, '<id>').slice(0, 50)] || 0) + 1;
    }
  }
  out.hrefPatterns = Object.entries(hrefCounts).sort((a, b) => b[1] - a[1]).slice(0, 10);

  // 2) Find elements containing the manat sign and gather their class chain.
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const samples = [];
  while (samples.length < 8) {
    const node = walker.nextNode();
    if (!node) break;
    const text = (node.nodeValue || '').trim();
    if (text.includes('₼') && text.length < 60) {
      const el = node.parentElement;
      const chain = [];
      let cur = el;
      let depth = 0;
      while (cur && depth < 6) {
        chain.push(
          (cur.tagName || '').toLowerCase() +
            (cur.className && typeof cur.className === 'string'
              ? '.' + cur.className.trim().replace(/\s+/g, '.')
              : '')
        );
        cur = cur.parentElement;
        depth += 1;
      }
      samples.push({ text, chain });
    }
  }
  out.priceSamples = samples;

  // 3) Count top-level repeated class names (likely the card container).
  const classCounts = {};
  for (const el of document.querySelectorAll('[class]')) {
    const cls = (el.getAttribute('class') || '').trim();
    if (!cls) continue;
    classCounts[cls] = (classCounts[cls] || 0) + 1;
  }
  out.topClasses = Object.entries(classCounts)
    .filter(([, n]) => n >= 5 && n <= 50)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 30)
    .map(([cls, n]) => ({ count: n, cls: cls.slice(0, 120) }));

  return out;
}
"""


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
        page.wait_for_timeout(2500)
        # Scroll once to trigger any lazy-loaded sections.
        page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1500)
        data: dict[str, Any] = page.evaluate(JS_PROBE)
        browser.close()

    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
