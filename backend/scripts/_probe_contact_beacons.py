"""Quick network probe for Adobe beacons on contact.html."""
import asyncio
import re
import json

from playwright.async_api import async_playwright


URL = "https://xerabank.xerago.com/contact.html"


async def main():
    beacons = []
    launch_urls = []
    datalayer_state = None

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        def on_request(req):
            u = req.url
            if "/b/ss/" in u:
                beacons.append({"url": u, "method": req.method, "post": req.post_data})
            if "launch-" in u and ".js" in u:
                launch_urls.append(u)

        page.on("request", on_request)
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(8000)

        datalayer_state = await page.evaluate(
            """() => {
                const serialize = (v) => {
                    if (v === null || v === undefined) return v;
                    if (Array.isArray(v)) return v.map(serialize);
                    if (typeof v === 'object') {
                        const o = {};
                        for (const [k, val] of Object.entries(v)) {
                            o[k] = (val && val.constructor && val.constructor.name === 'Date')
                                ? val.toISOString() : serialize(val);
                        }
                        return o;
                    }
                    return v;
                };
                return {
                    adobeDataLayer: serialize(window.adobeDataLayer || []),
                    dataLayer: serialize(window.dataLayer || []),
                    hasSatellite: typeof window._satellite !== 'undefined',
                    hasS: typeof window.s !== 'undefined',
                    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                    title: document.title,
                };
            }"""
        )

        await browser.close()

    print("=== LAUNCH SCRIPTS ===")
    for u in launch_urls:
        print(u)
        print("  regex match:", bool(re.search(r"launch-[a-zA-Z0-9]+\\.min\\.js", u)))

    print("\n=== ADOBE BEACONS (/b/ss/) ===")
    print(f"count: {len(beacons)}")
    for b in beacons:
        print(json.dumps(b, indent=2)[:1200])
        m = re.search(r"pageName=([^&]+)", b["url"])
        gn = re.search(r"gn=([^&]+)", b["url"])
        rsid = re.search(r"/b/ss/([^/]+)/", b["url"])
        print("  rsid:", rsid.group(1) if rsid else None)
        print("  pageName:", m.group(1) if m else None)
        print("  gn:", gn.group(1) if gn else None)
        if b.get("post"):
            for key in ("pageName", "gn"):
                if f"{key}=" in b["post"]:
                    print(f"  post {key} found")

    print("\n=== PAGE JS STATE ===")
    print(json.dumps(datalayer_state, indent=2)[:4000])

    page_load_events = []
    for layer_name in ("adobeDataLayer", "dataLayer"):
        layer = (datalayer_state or {}).get(layer_name) or []
        for entry in layer:
            if isinstance(entry, dict) and str(entry.get("event", "")).lower() in (
                "pageload",
                "page load",
                "page_load",
            ):
                page_load_events.append({"layer": layer_name, "entry": entry})
    print("\n=== pageLoad EVENTS IN LAYERS ===")
    print(json.dumps(page_load_events, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
