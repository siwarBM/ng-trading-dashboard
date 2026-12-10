#!/usr/bin/env python
"""Capture README screenshots of the running dashboard into docs/img/.

Start the app first (~/ng-dashboard-env/bin/streamlit run app.py), then:
    ~/ng-dashboard-env/bin/python scripts/screenshots.py [--url http://localhost:8501]
Needs: pip install playwright && python -m playwright install chromium
"""

import argparse
import os

from playwright.sync_api import sync_playwright

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "img")


def settle(page, ms=2500):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)  # let Plotly finish drawing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8501")
    args = parser.parse_args()
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1250}, device_scale_factor=1)
        page.goto(args.url)
        page.wait_for_selector(".answer", timeout=120_000)
        settle(page)
        page.screenshot(path=os.path.join(OUT, "simple.png"))

        page.locator('[data-testid="stSidebar"]').get_by_text("Expert mode", exact=True).click()
        page.wait_for_selector(".decision", timeout=60_000)
        settle(page)
        page.screenshot(path=os.path.join(OUT, "expert.png"))

        for tab, name in (("Weather", "weather.png"), ("Backtest", "backtest.png")):
            t = page.get_by_role("tab", name=tab)
            t.click()
            settle(page)
            t.evaluate("e => e.scrollIntoView({block: 'start'})")  # tab bar at the top
            page.wait_for_timeout(800)
            page.screenshot(path=os.path.join(OUT, name))

        mobile = browser.new_page(viewport={"width": 400, "height": 1400}, device_scale_factor=2)
        mobile.goto(args.url)
        mobile.wait_for_selector(".answer", timeout=120_000)
        settle(mobile)
        mobile.screenshot(path=os.path.join(OUT, "mobile.png"))
        browser.close()
    print("Wrote screenshots to %s" % OUT)


if __name__ == "__main__":
    main()
