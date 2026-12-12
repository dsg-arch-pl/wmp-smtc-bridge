"""
Builds the light "what is this for" picture at the top of the README (before / after),
as opposed to docs/diagram*.svg which explains how it works.

    pip install playwright
    playwright install chromium
    python tools/make_icon.py        # first: this picture embeds docs/icon.svg
    python tools/make_overview.py

Writes docs/overview.svg, docs/overview.pl.svg and the matching 2x PNG files.
"""
import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright

DOCS = Path(__file__).resolve().parent.parent / "docs"
FONT = "Inter,'Segoe UI',Arial,sans-serif"
W, H = 1440, 580
BLUE, ORANGE, MUTED, WHITE = "#4a9eff", "#ff9d2e", "#8fa2c8", "#ffffff"

TEXTS = {
    "en": dict(
        title="Your classic music player, in the modern Windows media controls",
        before="BEFORE", after="AFTER",
        unknown="Unknown app", track="—", artist="",
        source="Windows Media Player", name="Track title", sub="Artist · Album",
        cap_before="No title, no cover, no remote control",
        cap_after="Title, cover, progress and remote control",
        bridge="WMP-SMTC Bridge",
        players="Windows Media Player  ·  Winamp  ·  WACUP  ·  foobar2000  ·  MusicBee  ·  XMPlay",
        foot="Runs silently in the background  ·  no admin rights  ·  free and open source (MIT)",
    ),
    "pl": dict(
        title="Klasyczny odtwarzacz w nowoczesnych kontrolkach Windows",
        before="PRZED", after="PO",
        unknown="Nieznana aplikacja", track="—", artist="",
        source="Windows Media Player", name="Tytuł utworu", sub="Wykonawca · Album",
        cap_before="Bez tytułu, bez okładki, bez sterowania",
        cap_after="Tytuł, okładka, postęp i zdalne sterowanie",
        bridge="WMP-SMTC Bridge",
        players="Windows Media Player  ·  Winamp  ·  WACUP  ·  foobar2000  ·  MusicBee  ·  XMPlay",
        foot="Działa po cichu w tle  ·  bez uprawnień administratora  ·  za darmo, open source (MIT)",
    ),
}


def text(x, y, s, size, fill, weight=400, anchor="start", spacing=0):
    extra = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{s}</text>')


def flyout(x, y, t, after: bool) -> str:
    w, h = 420, 270
    dim = 1 if after else 0.28
    p = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="#0b1226" stroke="#2c3f6e" stroke-width="2"/>']
    # source row
    dot = ORANGE if after else "#5b6785"
    p.append(f'<circle cx="{x + 34}" cy="{y + 36}" r="8" fill="{dot}"/>')
    p.append(text(x + 52, y + 42, t["source"] if after else t["unknown"], 19,
                  "#c9d6f2" if after else "#7c89a8"))
    # cover
    cx, cy, s = x + 28, y + 66, 104
    if after:
        p.append('<defs><linearGradient id="cv" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8b5cf6"/>'
                 '<stop offset="1" stop-color="#2563eb"/></linearGradient></defs>')
        p.append(f'<rect x="{cx}" y="{cy}" width="{s}" height="{s}" rx="14" fill="url(#cv)"/>')
        p.append(f'<circle cx="{cx + 44}" cy="{cy + 72}" r="10" fill="#fff"/>'
                 f'<rect x="{cx + 51}" y="{cy + 24}" width="6" height="50" rx="3" fill="#fff"/>'
                 f'<path d="M{cx + 57} {cy + 24} q26 4 22 26 q-6 -12 -22 -12z" fill="#fff"/>')
    else:
        p.append(f'<rect x="{cx}" y="{cy}" width="{s}" height="{s}" rx="14" fill="#161f3a" stroke="#26345c" stroke-width="2"/>')
        p.append(text(cx + s / 2, cy + 68, "?", 54, "#3a4a78", 700, "middle"))
    # title lines
    if after:
        p.append(text(x + 154, y + 108, t["name"], 28, WHITE, 700))
        p.append(text(x + 154, y + 144, t["sub"], 20, MUTED))
    else:
        p.append(f'<rect x="{x + 154}" y="{y + 92}" width="150" height="18" rx="9" fill="#1d2848"/>')
        p.append(f'<rect x="{x + 154}" y="{y + 126}" width="100" height="14" rx="7" fill="#18223f"/>')
    # progress
    by = y + 196
    p.append(f'<rect x="{x + 28}" y="{by}" width="{w - 56}" height="6" rx="3" fill="#25335c" opacity="{1 if after else 0.5}"/>')
    if after:
        p.append(f'<rect x="{x + 28}" y="{by}" width="{(w - 56) * 0.42}" height="6" rx="3" fill="{BLUE}"/>')
        p.append(f'<circle cx="{x + 28 + (w - 56) * 0.42}" cy="{by + 3}" r="9" fill="#fff"/>')
    # controls
    mid, cy2 = x + w / 2, y + 238
    g = f'opacity="{dim}"'
    p.append(f'<g {g}><rect x="{mid - 86}" y="{cy2 - 11}" width="4" height="22" fill="#fff"/>'
             f'<path d="M{mid - 54} {cy2 - 11} L{mid - 80} {cy2} L{mid - 54} {cy2 + 11} Z" fill="#fff"/>'
             f'<circle cx="{mid}" cy="{cy2}" r="17" fill="#fff"/><path d="M{mid - 5} {cy2 - 8} L{mid + 8} {cy2} L{mid - 5} {cy2 + 8} Z" fill="#0b1226"/>'
             f'<rect x="{mid + 82}" y="{cy2 - 11}" width="4" height="22" fill="#fff"/>'
             f'<path d="M{mid + 54} {cy2 - 11} L{mid + 80} {cy2} L{mid + 54} {cy2 + 11} Z" fill="#fff"/></g>')
    return "".join(p)


def arrow(x1, x2, y) -> str:
    return (f'<line x1="{x1}" y1="{y}" x2="{x2 - 16}" y2="{y}" stroke="{BLUE}" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M{x2 - 22} {y - 15} L{x2} {y} L{x2 - 22} {y + 15} Z" fill="{BLUE}"/>')


def build(lang: str) -> str:
    t = TEXTS[lang]
    icon = (DOCS / "icon.svg").read_text(encoding="utf-8")
    inner = re.sub(r"^<svg[^>]*>|</svg>\s*$", "", icon.strip())
    inner = inner.replace('id="bg"', 'id="ibg"').replace("url(#bg)", "url(#ibg)")
    ax, bx = 80, W - 80 - 420
    y0 = 150
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs><linearGradient id="obg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0f1a38"/>'
        '<stop offset="1" stop-color="#070b17"/></linearGradient></defs>',
        f'<rect width="{W}" height="{H}" fill="url(#obg)"/>',
        text(W / 2, 74, t["title"], 40, WHITE, 700, "middle"),
        text(ax + 210, y0 - 16, t["before"], 17, "#6f7fa6", 700, "middle", 3),
        text(bx + 210, y0 - 16, t["after"], 17, BLUE, 700, "middle", 3),
        flyout(ax, y0, t, False), flyout(bx, y0, t, True),
        arrow(ax + 420 + 24, W / 2 - 84, y0 + 135), arrow(W / 2 + 60, bx - 24, y0 + 135),
        f'<svg x="{W / 2 - 60}" y="{y0 + 75}" width="120" height="120" viewBox="0 0 256 256">{inner}</svg>',
        text(W / 2, y0 + 232, t["bridge"], 22, WHITE, 700, "middle"),
        text(ax + 210, y0 + 306, t["cap_before"], 19, MUTED, 400, "middle"),
        text(bx + 210, y0 + 306, t["cap_after"], 19, "#c9d6f2", 400, "middle"),
        text(W / 2, H - 62, t["players"], 21, "#c9d6f2", 600, "middle"),
        text(W / 2, H - 24, t["foot"], 17, "#6f7fa6", 400, "middle"),
        "</svg>",
    ]
    return "".join(parts)


async def main() -> None:
    names = {"en": "overview.svg", "pl": "overview.pl.svg"}
    for lang, name in names.items():
        (DOCS / name).write_text(build(lang), encoding="utf-8")
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        for name in names.values():
            await page.goto((DOCS / name).as_uri())
            await page.screenshot(path=str(DOCS / name.replace(".svg", ".png")))
            print("rendered", name)
        await browser.close()


asyncio.run(main())
