"""Inspect Launch console errors and extension state on contact.html."""
import asyncio
import json

from playwright.async_api import async_playwright

URL = "https://xerabank.xerago.com/contact.html"


async def main():
    console_msgs = []
    page_errors = []
    beacons = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        page.on("console", lambda m: console_msgs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("request", lambda r: beacons.append(r.url) if "/b/ss/" in r.url else None)

        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(5000)

        diag = await page.evaluate(
            """() => {
                const out = {
                    hasSatellite: !!window._satellite,
                    hasS: !!window.s,
                    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                    adobeDataLayerLen: (window.adobeDataLayer || []).length,
                };
                try {
                    if (window._satellite && window._satellite.property) {
                        out.propertyName = window._satellite.property.name;
                    }
                } catch (e) { out.propertyError = String(e); }
                try {
                    if (window._satellite && window._satellite.company) {
                        out.company = window._satellite.company;
                    }
                } catch (e) {}
                return out;
            }"""
        )

        await browser.close()

    print("=== DIAG ===")
    print(json.dumps(diag, indent=2))
    print(f"\n=== BEACONS: {len(beacons)} ===")
    print("\n=== PAGE ERRORS ===")
    for e in page_errors[:20]:
        print(e)
    print("\n=== CONSOLE (adobe/launch/satellite/analytics) ===")
    keys = ("satellite", "adobe", "launch", "analytics", "appmeasurement", "error", "rsid", "beacon")
    for msg in console_msgs:
        low = msg.lower()
        if any(k in low for k in keys):
            print(msg)


if __name__ == "__main__":
    asyncio.run(main())
