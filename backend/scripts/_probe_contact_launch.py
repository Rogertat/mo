"""Deep Launch/runtime probe for contact.html."""
import asyncio
import json
import re

from playwright.async_api import async_playwright

URL = "https://xerabank.xerago.com/contact.html"


async def main():
    beacons = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        def on_request(req):
            if "/b/ss/" in req.url:
                beacons.append(req.url)

        page.on("request", on_request)
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(3000)

        before = len(beacons)
        # Re-push pageLoad after Launch is fully loaded
        await page.evaluate(
            """() => {
                window.adobeDataLayer = window.adobeDataLayer || [];
                window.adobeDataLayer.push({
                    event: 'pageLoad',
                    pageInfo: {
                        name: document.title,
                        url: location.href,
                        applicationStatus: 'Test-retry'
                    }
                });
            }"""
        )
        await page.wait_for_timeout(5000)

        state = await page.evaluate(
            """() => ({
                satelliteVersion: window._satellite && window._satellite.buildInfo
                    ? window._satellite.buildInfo : null,
                tracker: window.s
                    ? { account: window.s.account, pageName: window.s.pageName, tl: typeof window.s.tl }
                    : null,
                launchScript: [...document.querySelectorAll('script[src*="launch-"]')].map(s => s.src),
            })"""
        )

        await browser.close()

    print("beacons before retry:", before)
    print("beacons after retry:", len(beacons))
    for u in beacons:
        print(" ", u[:200])
    print("runtime:", json.dumps(state, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
