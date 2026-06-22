"""Test which adobeDataLayer event keys trigger beacons."""
import asyncio

from playwright.async_api import async_playwright

URL = "https://xerabank.xerago.com/contact.html"
EVENTS_TO_TRY = [
    "pageLoad",
    "Page Load",
    "pageload",
    "Global Page Load",
    "global page load",
]


async def try_event(event_name: str) -> int:
    beacons = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        page.on("request", lambda req: beacons.append(req.url) if "/b/ss/" in req.url else None)
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(2000)
        beacons.clear()
        await page.evaluate(
            """(eventName) => {
                window.adobeDataLayer = window.adobeDataLayer || [];
                window.adobeDataLayer.push({
                    event: eventName,
                    pageInfo: {
                        name: document.title,
                        url: location.href,
                        applicationStatus: 'probe'
                    }
                });
            }""",
            event_name,
        )
        await page.wait_for_timeout(5000)
        await browser.close()
    return len(beacons)


async def main():
    for ev in EVENTS_TO_TRY:
        count = await try_event(ev)
        print(f"event={ev!r} => beacons={count}")


if __name__ == "__main__":
    asyncio.run(main())
