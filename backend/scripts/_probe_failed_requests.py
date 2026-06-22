"""Capture failed network requests on contact.html."""
import asyncio

from playwright.async_api import async_playwright

URL = "https://xerabank.xerago.com/contact.html"


async def main():
    failed = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        def on_response(resp):
            if resp.status >= 400:
                failed.append((resp.status, resp.url))

        page.on("response", on_response)
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(3000)
        await browser.close()

    print(f"failed requests: {len(failed)}")
    for status, url in failed:
        print(status, url)


if __name__ == "__main__":
    asyncio.run(main())
