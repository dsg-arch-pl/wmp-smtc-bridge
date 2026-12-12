"""Generates docs/diagram.svg (EN) and docs/diagram.pl.svg (PL).

Edit the texts in the T dict, run this script, then render the PNGs with render_diagram.py.
"""
from pathlib import Path
from xml.sax.saxutils import escape as esc

DOCS = Path(__file__).resolve().parent.parent / "docs"

W, H = 1440, 760
BLUE, ORANGE = "#4da3ff", "#ff9f2e"
TXT, MUTED = "#f2f5fb", "#9fb0d0"
CARD_X = (40, 550, 1060)
CARD_W, CARD_Y, CARD_H = 340, 150, 490

T = {
 "en": dict(
  sub="Legacy Windows Media Player, Winamp and other classic players in the Windows media controls",
  wmp_t="Classic players", wmp_s="WMP · Winamp · WACUP · foobar2000 …",
  rows_h="WHAT THE BRIDGE READS",
  rows=[("WMP window", "UI Automation"), ("WMP open files", "candidates"),
        ("Winamp · WACUP", "message API"), ("foobar2000 · MusicBee", "window title")],
  br_t="WMP → SMTC Bridge", br_s="wmp-smtc-bridge.exe",
  steps=[("Detect the player", "one bridge per player"),
         ("Identify the playing file", "WMP UI · Winamp IPC · others: title"),
         ("Read tags and cover art", "mutagen: title, artist, album, length"),
         ("Publish an SMTC session", "own source name for each player")],
  pill="watcher: runs together with the player",
  win_t="Windows 11", win_s="media flyout · lock screen · SMTC apps",
  src="Source app", track="Track title", artist="Artist · Album",
  win_note=["Any app that reads SMTC", "now sees real data"],
  a1=["UI Automation", "+ IPC + titles"], a2=["SMTC session:", "title, cover, progress"],
  a3=["play · pause · next", "previous · seek"], a4=["WM_APPCOMMAND · IPC", "+ WMP seek-bar click"],
  leg_data="data (read)", leg_ctl="commands (control)",
  foot="A background watcher starts a bridge when a supported player opens and stops it when the player closes."),
 "pl": dict(
  sub="Starszy Windows Media Player, Winamp i inne klasyczne odtwarzacze w kontrolkach multimediów Windows",
  wmp_t="Klasyczne odtwarzacze", wmp_s="WMP · Winamp · WACUP · foobar2000 …",
  rows_h="CO ODCZYTUJE MOSTEK",
  rows=[("okno WMP", "UI Automation"), ("otwarte pliki WMP", "kandydaci"),
        ("Winamp · WACUP", "API komunikatów"), ("foobar2000 · MusicBee", "tytuł okna")],
  br_t="WMP → SMTC Bridge", br_s="wmp-smtc-bridge.exe",
  steps=[("Rozpoznaj odtwarzacz", "osobny mostek dla każdego"),
         ("Ustal grający plik", "WMP UI · Winamp IPC · inne: tytuł"),
         ("Odczytaj tagi i okładkę", "mutagen: tytuł, artysta, album, czas"),
         ("Opublikuj sesję SMTC", "własna nazwa źródła dla każdego")],
  pill="watcher: działa razem z odtwarzaczem",
  win_t="Windows 11", win_s="panel multimediów · ekran blokady · SMTC",
  src="Aplikacja źródłowa", track="Tytuł utworu", artist="Wykonawca · Album",
  win_note=["Każda aplikacja czytająca SMTC", "widzi teraz prawdziwe dane"],
  a1=["UI Automation", "+ IPC + tytuły"], a2=["sesja SMTC:", "tytuł, okładka, postęp"],
  a3=["play · pauza · dalej", "wstecz · przewijanie"], a4=["WM_APPCOMMAND · IPC", "+ klik w pasek WMP"],
  leg_data="dane (odczyt)", leg_ctl="polecenia (sterowanie)",
  foot="Watcher w tle uruchamia mostek, gdy otwierasz obsługiwany odtwarzacz, i zatrzymuje go po jego zamknięciu."),
}


def text(x, y, s, size=16, fill=TXT, weight=400, anchor="start", mono=False):
    fam = "'JetBrains Mono','DejaVu Sans Mono',Consolas,monospace" if mono else \
          "Inter,'Segoe UI',Arial,sans-serif"
    return (f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{esc(s)}</text>')


def card(i, title, sub):
    x = CARD_X[i]
    cx = x + CARD_W / 2
    out = [f'<rect x="{x}" y="{CARD_Y}" width="{CARD_W}" height="{CARD_H}" rx="18" '
           f'fill="url(#card)" stroke="#2a3b66" stroke-width="1.5"/>',
           text(cx, CARD_Y + 44, title, 25, TXT, 700, "middle"),
           text(cx, CARD_Y + 70, sub, 14.5, MUTED, 400, "middle", mono=(i != 2)),
           f'<line x1="{x+24}" y1="{CARD_Y+92}" x2="{x+CARD_W-24}" y2="{CARD_Y+92}" '
           f'stroke="#2a3b66" stroke-width="1.5"/>']
    return "\n".join(out)


def arrow(x1, x2, y, color, marker, lines, above=True):
    out = [f'<path d="M{x1} {y} L{x2} {y}" stroke="{color}" stroke-width="4" '
           f'stroke-linecap="round" marker-end="url(#{marker})" fill="none"/>']
    mid = (x1 + x2) / 2
    base = y - 40 if above else y + 28
    for k, line in enumerate(lines):
        out.append(text(mid, base + k * 19, line, 14.5, TXT if k == 0 else MUTED, 600 if k == 0 else 400, "middle"))
    return "\n".join(out)


def svg(lang):
    t = T[lang]
    p = []
    p.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
             f'role="img" aria-labelledby="t d"><title id="t">WMP → SMTC Bridge</title>'
             f'<desc id="d">{esc(t["sub"])}</desc>')
    p.append(f'''<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a1020"/><stop offset="1" stop-color="#101b36"/></linearGradient>
<linearGradient id="card" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#14203d"/><stop offset="1" stop-color="#0f182f"/></linearGradient>
<linearGradient id="wmpbox" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2f7fe0"/><stop offset="1" stop-color="#173d7a"/></linearGradient>
<radialGradient id="wmpball" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stop-color="#ffc766"/><stop offset="1" stop-color="#f07a10"/></radialGradient>
<linearGradient id="cover" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8b5cf6"/><stop offset="1" stop-color="#2563eb"/></linearGradient>
<marker id="ab" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker>
<marker id="ao" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="{ORANGE}"/></marker>
</defs>''')
    p.append(f'<rect width="{W}" height="{H}" fill="url(#bg)"/>')
    p.append(text(W / 2, 72, "WMP → SMTC Bridge", 46, TXT, 800, "middle"))
    p.append(text(W / 2, 110, t["sub"], 22, MUTED, 400, "middle"))

    # ---- left card
    p.append(card(0, t["wmp_t"], t["wmp_s"]))
    cx = CARD_X[0] + CARD_W / 2
    # two player badges: WMP (blue box, orange ball) and Winamp (dark box, equalizer bars)
    bw, gap = 104, 28
    x_w, x_a, by = cx - bw - gap / 2, cx + gap / 2, CARD_Y + 128
    wc = x_w + bw / 2
    p.append(f'<rect x="{x_w}" y="{by}" width="{bw}" height="{bw}" rx="22" fill="url(#wmpbox)" stroke="#5aa2f0" stroke-width="2"/>')
    p.append(f'<circle cx="{wc}" cy="{by+bw/2}" r="38" fill="url(#wmpball)"/>')
    p.append(f'<path d="M{wc-11} {by+bw/2-20} L{wc+22} {by+bw/2} L{wc-11} {by+bw/2+20} Z" fill="#fff"/>')
    p.append(f'<rect x="{x_a}" y="{by}" width="{bw}" height="{bw}" rx="22" fill="#171b26" stroke="#4a5470" stroke-width="2"/>')
    for k, h in enumerate((34, 58, 44, 70, 40)):
        bx = x_a + 16 + k * 15
        p.append(f'<rect x="{bx}" y="{by+bw-16-h}" width="10" height="{h}" rx="2" fill="{ORANGE}"/>')
    p.append(text(wc, by + bw + 22, "WMP", 14, MUTED, 600, "middle"))
    p.append(text(x_a + bw / 2, by + bw + 22, "Winamp", 14, MUTED, 600, "middle"))
    p.append(text(CARD_X[0] + 30, CARD_Y + 294, t["rows_h"], 12.5, BLUE, 700).replace('<text ', '<text letter-spacing="1.6" ', 1))
    for r, (a, b) in enumerate(t["rows"]):
        y = CARD_Y + 332 + r * 42
        x0 = CARD_X[0] + 30
        p.append(f'<circle cx="{x0+5}" cy="{y-5}" r="4.5" fill="{BLUE}"/>')
        p.append(f'<text x="{x0+22}" y="{y}" font-family="Inter,\'Segoe UI\',Arial,sans-serif" font-size="16">'
                 f'<tspan fill="{MUTED}">{esc(a)}</tspan><tspan fill="{BLUE}" font-weight="700">  →  </tspan>'
                 f'<tspan fill="{TXT}" font-weight="600">{esc(b)}</tspan></text>')

    # ---- middle card
    p.append(card(1, t["br_t"], t["br_s"]))
    x1 = CARD_X[1]
    for k, (a, b) in enumerate(t["steps"]):
        y = CARD_Y + 138 + k * 80
        p.append(f'<circle cx="{x1+44}" cy="{y}" r="16" fill="{BLUE}" fill-opacity="0.18" stroke="{BLUE}" stroke-width="2"/>')
        p.append(text(x1 + 44, y + 6, str(k + 1), 17, BLUE, 700, "middle"))
        p.append(text(x1 + 74, y - 2, a, 18.5, TXT, 700))
        p.append(text(x1 + 74, y + 21, b, 14.5, MUTED))
    py = CARD_Y + CARD_H - 56
    p.append(f'<rect x="{x1+24}" y="{py}" width="{CARD_W-48}" height="36" rx="18" fill="{ORANGE}" fill-opacity="0.14" stroke="{ORANGE}" stroke-width="1.5"/>')
    p.append(text(x1 + CARD_W / 2, py + 23.5, t["pill"], 14, "#ffd9a3", 600, "middle"))

    # ---- right card (Windows 11 + mock flyout)
    p.append(card(2, t["win_t"], t["win_s"]))
    x2 = CARD_X[2]
    mx, my = x2 + 22, CARD_Y + 112
    p.append(f'<rect x="{mx}" y="{my}" width="296" height="292" rx="14" fill="#0b1224" stroke="#2f4373" stroke-width="1.5"/>')
    p.append(f'<circle cx="{mx+24}" cy="{my+27}" r="8" fill="url(#wmpball)"/>')
    p.append(text(mx + 40, my + 32, t["src"], 14, MUTED))
    p.append(f'<rect x="{mx+16}" y="{my+52}" width="84" height="84" rx="10" fill="url(#cover)"/>')
    nx, ny = mx + 58, my + 100  # music note
    p.append(f'<g fill="#fff" fill-opacity="0.92"><circle cx="{nx-6}" cy="{ny+14}" r="8"/>'
             f'<rect x="{nx+0}" y="{ny-22}" width="4" height="36"/>'
             f'<path d="M{nx} {ny-22} q18 4 14 22 q-2 -12 -14 -12z"/></g>')
    p.append(text(mx + 114, my + 86, t["track"], 19, TXT, 700))
    p.append(text(mx + 114, my + 110, t["artist"], 14, MUTED))
    ty = my + 176
    p.append(f'<line x1="{mx+16}" y1="{ty}" x2="{mx+280}" y2="{ty}" stroke="#34466f" stroke-width="6" stroke-linecap="round"/>')
    p.append(f'<line x1="{mx+16}" y1="{ty}" x2="{mx+122}" y2="{ty}" stroke="{BLUE}" stroke-width="6" stroke-linecap="round"/>')
    p.append(f'<circle cx="{mx+122}" cy="{ty}" r="8.5" fill="#fff"/>')
    p.append(text(mx + 16, ty + 30, "1:12", 12.5, MUTED))
    p.append(text(mx + 280, ty + 30, "3:05", 12.5, MUTED, 400, "end"))
    cy, ccx = my + 250, mx + 148
    p.append(f'<g fill="#fff"><rect x="{ccx-72}" y="{cy-10}" width="3.5" height="20"/>'
             f'<path d="M{ccx-48} {cy-10} L{ccx-68} {cy} L{ccx-48} {cy+10}Z"/>'
             f'<rect x="{ccx+68.5}" y="{cy-10}" width="3.5" height="20"/>'
             f'<path d="M{ccx+48} {cy-10} L{ccx+68} {cy} L{ccx+48} {cy+10}Z"/></g>')
    p.append(f'<circle cx="{ccx}" cy="{cy}" r="21" fill="#fff"/><path d="M{ccx-6} {cy-10} L{ccx+11} {cy} L{ccx-6} {cy+10}Z" fill="#0b1224"/>')
    for k, line in enumerate(t["win_note"]):
        p.append(text(x2 + CARD_W / 2, CARD_Y + 452 + k * 20, line, 15, MUTED, 400, "middle"))

    # ---- arrows between cards
    gl, gr = CARD_X[0] + CARD_W + 14, CARD_X[1] - 14
    hl, hr = CARD_X[1] + CARD_W + 14, CARD_X[2] - 14
    y_data, y_ctl = CARD_Y + 150, CARD_Y + 300
    p.append(arrow(gl, gr, y_data, BLUE, "ab", t["a1"]))
    p.append(arrow(hl, hr, y_data, BLUE, "ab", t["a2"]))
    p.append(arrow(hr, hl, y_ctl, ORANGE, "ao", t["a3"], above=False))
    p.append(arrow(gr, gl, y_ctl, ORANGE, "ao", t["a4"], above=False))

    # ---- legend + footer
    ly = 686
    p.append(f'<path d="M{W/2-250} {ly} L{W/2-210} {ly}" stroke="{BLUE}" stroke-width="4" stroke-linecap="round" marker-end="url(#ab)"/>')
    p.append(text(W / 2 - 196, ly + 5, t["leg_data"], 15, MUTED))
    p.append(f'<path d="M{W/2+30} {ly} L{W/2+70} {ly}" stroke="{ORANGE}" stroke-width="4" stroke-linecap="round" marker-end="url(#ao)"/>')
    p.append(text(W / 2 + 84, ly + 5, t["leg_ctl"], 15, MUTED))
    p.append(text(W / 2, 730, t["foot"], 15.5, MUTED, 400, "middle"))
    p.append("</svg>")
    return "\n".join(p)


if __name__ == "__main__":
    for lang, name in (("en", "diagram.svg"), ("pl", "diagram.pl.svg")):
        (DOCS / name).write_text(svg(lang), encoding="utf-8")
        print("wrote", DOCS / name)
