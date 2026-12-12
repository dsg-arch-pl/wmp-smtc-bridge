"""
Builds the program icon and the GitHub images.

    pip install playwright pillow
    playwright install chromium
    python tools/make_icon.py

Writes:
    assets/icon.ico              multi-size icon (16-256 px) used by build_exe.py for the exe
    docs/icon.svg, docs/icon.png full icon (256 px)
    docs/social-preview.png      1280x640 image for GitHub (Settings -> Social preview)

Design: a bridge arch (blue = the old player side, orange = the Winamp side) over equalizer
bars. Three drawings, because detail disappears at small sizes:
    full   (64-256 px)  towers, hangers, deck, segmented bars
    medium (32-48 px)   no hangers, solid bars
    small  (16-24 px)   thick arch and three bars only
"""
import asyncio
import struct
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
BLUE, ORANGE, WHITE = "#1a8cf0", "#f26513", "#ffffff"
BG1, BG2, EDGE = "#16254a", "#0a1020", "#2a3c68"


def _frame(inset: float, radius: float, body: str) -> str:
    size = 256 - 2 * inset
    return (
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG2}"/>'
        "</linearGradient></defs>"
        f'<rect x="{inset}" y="{inset}" width="{size}" height="{size}" rx="{radius}" fill="url(#bg)"/>'
        f'<rect x="{inset + 1.5}" y="{inset + 1.5}" width="{size - 3}" height="{size - 3}" '
        f'rx="{radius - 1.5}" fill="none" stroke="{EDGE}" stroke-width="3"/>' + body
    )


def full() -> str:
    b = []
    # arch halves
    b.append(f'<path d="M40 142 Q70 66 128 62" fill="none" stroke="{BLUE}" stroke-width="15" stroke-linecap="round"/>')
    b.append(f'<path d="M128 62 Q186 66 216 142" fill="none" stroke="{ORANGE}" stroke-width="15" stroke-linecap="round"/>')
    # towers
    b.append(f'<rect x="99" y="42" width="13" height="104" rx="6.5" fill="{BLUE}"/>')
    b.append(f'<rect x="144" y="42" width="13" height="104" rx="6.5" fill="{ORANGE}"/>')
    # hangers
    for x, c in ((78, BLUE), (62, BLUE), (178, ORANGE), (194, ORANGE)):
        top = 70 if x in (78, 178) else 92
        b.append(f'<rect x="{x - 2.5}" y="{top}" width="5" height="{140 - top}" rx="2.5" fill="{c}"/>')
    # deck
    b.append(f'<path d="M34 152 Q128 108 222 152" fill="none" stroke="{WHITE}" stroke-width="14" stroke-linecap="round"/>')
    # equalizer: 6 columns of 13 px blocks
    counts = [1, 2, 3, 3, 2, 1]
    for i, n in enumerate(counts):
        x = 40 + i * 32
        c = BLUE if i < 3 else ORANGE
        for k in range(n):
            y = 209 - k * 16
            b.append(f'<rect x="{x}" y="{y}" width="26" height="13" rx="3.5" fill="{c}"/>')
    return _frame(8, 52, "".join(b))


def medium() -> str:
    b = []
    b.append(f'<path d="M42 136 Q70 62 128 58" fill="none" stroke="{BLUE}" stroke-width="22" stroke-linecap="round"/>')
    b.append(f'<path d="M128 58 Q186 62 214 136" fill="none" stroke="{ORANGE}" stroke-width="22" stroke-linecap="round"/>')
    b.append(f'<rect x="96" y="38" width="18" height="100" rx="9" fill="{BLUE}"/>')
    b.append(f'<rect x="142" y="38" width="18" height="100" rx="9" fill="{ORANGE}"/>')
    b.append(f'<path d="M32 150 Q128 104 224 150" fill="none" stroke="{WHITE}" stroke-width="18" stroke-linecap="round"/>')
    for i, (h, c) in enumerate(((34, BLUE), (52, BLUE), (62, ORANGE), (40, ORANGE))):
        x = 40 + i * 48
        b.append(f'<rect x="{x}" y="{216 - h}" width="36" height="{h}" rx="6" fill="{c}"/>')
    return _frame(6, 50, "".join(b))


def small() -> str:
    b = []
    b.append(f'<path d="M36 130 Q60 44 128 42" fill="none" stroke="{BLUE}" stroke-width="32" stroke-linecap="round"/>')
    b.append(f'<path d="M128 42 Q196 44 220 130" fill="none" stroke="{ORANGE}" stroke-width="32" stroke-linecap="round"/>')
    for x, h, c in ((40, 70, BLUE), (100, 104, WHITE), (160, 82, ORANGE)):
        b.append(f'<rect x="{x}" y="{226 - h}" width="56" height="{h}" rx="9" fill="{c}"/>')
    return _frame(3, 46, "".join(b))


def svg(inner: str, size: int = 256) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="{size}" height="{size}">'
            f"{inner}</svg>")


def social() -> str:
    bars = []
    for i in range(46):  # faint decorative waveform
        h = 30 + (i * 37 % 90)
        bars.append(f'<rect x="{40 + i * 26}" y="{320 - h / 2}" width="10" height="{h}" rx="5" fill="#1b2a52" opacity="0.55"/>')
    font = "Inter,'Segoe UI',Arial,sans-serif"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640" width="1280" height="640">'
        '<defs><linearGradient id="sbg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#0f1a38"/><stop offset="1" stop-color="#070b17"/></linearGradient></defs>'
        '<rect width="1280" height="640" fill="url(#sbg)"/>' + "".join(bars)
        + f'<svg x="80" y="190" width="260" height="260" viewBox="0 0 256 256">{full()}</svg>'
        f'<text x="390" y="290" font-family="{font}" font-size="74" font-weight="700" fill="#ffffff">WMP-SMTC Bridge</text>'
        f'<text x="394" y="352" font-family="{font}" font-size="30" fill="#9db0d4">Legacy Windows Media Player and classic Winamp</text>'
        f'<text x="394" y="394" font-family="{font}" font-size="30" fill="#9db0d4">in the Windows 11 media controls</text>'
        f'<text x="394" y="480" font-family="{font}" font-size="24" fill="{ORANGE}" font-weight="600">github.com/dsg-arch-pl/wmp-smtc-bridge</text>'
        '</svg>'
    )


def write_ico(entries: list[tuple[int, bytes]], path: Path) -> None:
    """ICO file with one PNG image per size (Windows Vista and newer)."""
    head = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    table, blobs = b"", b""
    for size, png in entries:
        table += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    path.write_bytes(head + table + blobs)


async def render(page, markup: str, size: int, path: Path | None = None) -> bytes:
    await page.set_viewport_size({"width": size, "height": size})
    await page.set_content(f'<html><body style="margin:0;background:transparent">{markup}</body></html>')
    return await page.screenshot(path=str(path) if path else None, omit_background=True)


async def main() -> None:
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "icon.svg").write_text(svg(full()), encoding="utf-8")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        entries = []
        for size in (16, 24, 32, 48, 64, 128, 256):
            drawing = small() if size <= 24 else medium() if size <= 48 else full()
            entries.append((size, await render(page, svg(drawing, size), size)))
        write_ico(entries, ROOT / "assets" / "icon.ico")
        await render(page, svg(full(), 256), 256, ROOT / "docs" / "icon.png")
        await page.set_viewport_size({"width": 1280, "height": 640})
        await page.set_content(f'<html><body style="margin:0">{social()}</body></html>')
        await page.screenshot(path=str(ROOT / "docs" / "social-preview.png"))
        await browser.close()
    print("wrote assets/icon.ico, docs/icon.svg, docs/icon.png, docs/social-preview.png")


asyncio.run(main())
