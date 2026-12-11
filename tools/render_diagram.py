"""
Renders docs/diagram*.svg to PNG (2x) with a headless browser.

    pip install playwright
    playwright install chromium
    python tools/make_diagram.py
    python tools/render_diagram.py
"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

DOCS = Path(__file__).resolve().parent.parent / "docs"


async def main() -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1440, "height": 760}, device_scale_factor=2)
        for svg in ("diagram.svg", "diagram.pl.svg"):
            await page.goto((DOCS / svg).as_uri())
            await page.screenshot(path=str(DOCS / svg.replace(".svg", ".png")))
            print("rendered", svg)
        await browser.close()


asyncio.run(main())
