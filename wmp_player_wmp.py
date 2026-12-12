"""
Windows Media Player driver (legacy wmplayer.exe).

  * position, play/pause and now-playing text: UI Automation of the WMP window (own thread)
  * track file: files open in wmplayer.exe (psutil), matched by the text shown in the UI
  * buttons: WM_APPCOMMAND posted straight to the WMP window (no feedback loop)

The UI element names are for the Polish WMP; for other languages use config.json.
Works in the library view and in the Now Playing view (there the visible texts are
scanned, because the 'metadata' box does not exist).
"""
import ctypes
import threading
import time
from ctypes import wintypes
from pathlib import Path

import psutil

from wmp_common import PLAYERS, load_config
from wmp_media import AUDIO_EXTS
from wmp_selector import TrackSelector

user32 = ctypes.windll.user32
WM_APPCOMMAND = 0x0319
APPCOMMAND = {"next": 11, "previous": 12, "play": 14, "pause": 14}  # 14 = play/pause toggle

TRY_SET_VALUE = False  # WMP rejects SetValue on its seek slider; keep off unless your build allows it
SCAN_EVERY = 2.5       # s between text scans (only when there is no 'metadata' box)
SCAN_DEPTH = 14
TEXT_TYPES = {"TextControl", "ListItemControl", "DataItemControl", "EditControl", "HyperlinkControl"}

# WMP UI element names (language-dependent; defaults are for the Polish WMP)
SEEK_NAMES = ("Szukaj", "Seek")
POS_NAMES = ("Pozycja bieżąca", "Current position")
PAUSE_NAMES = {"wstrzymaj", "pause"}   # button shown while WMP is PLAYING
PLAY_NAMES = {"odtwórz", "play"}       # button shown while WMP is paused


def _apply_config() -> None:
    global SEEK_NAMES, POS_NAMES, PAUSE_NAMES, PLAY_NAMES
    cfg = load_config()
    if "seek_names" in cfg:
        SEEK_NAMES = tuple(str(x) for x in cfg["seek_names"])
    if "pos_names" in cfg:
        POS_NAMES = tuple(str(x) for x in cfg["pos_names"])
    if "pause_names" in cfg:
        PAUSE_NAMES = {str(x).lower() for x in cfg["pause_names"]}
    if "play_names" in cfg:
        PLAY_NAMES = {str(x).lower() for x in cfg["play_names"]}


def parse_seconds(text: str) -> float:
    t = text.strip().replace(",", ".")
    if ":" in t:
        sec = 0.0
        for part in t.split(":"):
            sec = sec * 60 + float(part)
        return sec
    return float(t)


# ---------------------------------------------------------------- UI Automation (thread)
class WmpUi:
    """Reads position, play state and metadata from the WMP window in a separate thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = {"position": None, "playing": None, "metadata": "", "texts": []}
        self._pending_seek: float | None = None
        self.duration = 0.0  # set by the main loop; needed to click the seek bar
        threading.Thread(target=self._safe_run, daemon=True).start()

    def request_seek(self, seconds: float) -> None:
        """Requests a WMP seek to the given second (executed by the UI thread)."""
        with self._lock:
            self._pending_seek = max(0.0, float(seconds))

    def _do_seek(self, auto, seek, target: float) -> None:
        # 1) optional: the slider's value pattern (off by default, WMP rejects it)
        if TRY_SET_VALUE:
            try:
                seek.GetValuePattern().SetValue(f"{target:.3f}".replace(".", ","))
                time.sleep(0.4)
                now = parse_seconds(seek.GetValuePattern().Value)
                if abs(now - target) <= 3:
                    print(f"Seeked WMP to {int(target)}s (SetValue)")
                    return
                print(f"SetValue had no effect (position {now:.0f}s, target {target:.0f}s)")
            except Exception as e:  # noqa: BLE001
                print("SetValue failed:", e)
        # 2) click the seek bar at the right spot (moves the mouse pointer)
        dur = self.duration
        if dur <= 0:
            print("Cannot seek: unknown track duration")
            return
        try:
            r = seek.BoundingRectangle
            print(f"Seek bar: {r}, track duration {dur:.0f}s")
            ratio = min(max(target / dur, 0.0), 1.0)
            x = r.left + int(r.width() * ratio)
            y = r.top + r.height() // 2
            old = auto.GetCursorPos()
            auto.Click(x, y)
            auto.SetCursorPos(*old)
            print(f"Seeked WMP to {int(target)}s (bar click)")
        except Exception as e:  # noqa: BLE001
            print("Seek failed:", e)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _set(self, st: dict) -> None:
        with self._lock:
            self._state = st

    @staticmethod
    def _find(win, kind: str, names):
        for n in names:
            c = getattr(win, kind)(Name=n)
            if c.Exists(0, 0):
                return c
        return None

    @staticmethod
    def _scan_texts(auto, win) -> list[str]:
        out: list[str] = []
        try:
            for ctrl, _depth in auto.WalkControl(win, includeTop=False, maxDepth=SCAN_DEPTH):
                if ctrl.ControlTypeName in TEXT_TYPES:
                    n = (ctrl.Name or "").strip()
                    if 0 < len(n) < 200 and n not in out:
                        out.append(n)
                    if len(out) >= 80:
                        break
        except Exception:  # noqa: BLE001
            pass
        return out

    def _safe_run(self) -> None:
        try:
            self._run()
        except Exception as e:  # noqa: BLE001
            print("UI Automation thread stopped:", e)

    def _run(self) -> None:
        import uiautomation as auto

        win = seek = posbox = meta = grp = None
        texts: list[str] = []
        last_scan = 0.0
        while True:
            st = {"position": None, "playing": None, "metadata": "", "texts": []}
            try:
                if win is None:
                    w = auto.WindowControl(searchDepth=1, ClassName="WMPlayerApp")
                    if w.Exists(0, 0):
                        win = w
                elif not win.Exists(0, 0):
                    win = seek = posbox = meta = grp = None

                if win is not None:
                    if seek is None:
                        seek = self._find(win, "SliderControl", SEEK_NAMES)
                    if posbox is None:
                        posbox = self._find(win, "EditControl", POS_NAMES)
                    if meta is None:
                        meta = self._find(win, "EditControl", ("metadata",))
                    if grp is None:
                        g = win.GroupControl(Name="TransportButtongroup")
                        grp = g if g.Exists(0, 0) else None

                    if seek is not None:
                        try:
                            st["position"] = parse_seconds(seek.GetValuePattern().Value)
                        except Exception:
                            seek = None
                    if st["position"] is None and posbox is not None:
                        try:
                            st["position"] = parse_seconds(posbox.GetValuePattern().Value)
                        except Exception:
                            posbox = None
                    if meta is not None:
                        try:
                            st["metadata"] = meta.GetValuePattern().Value or ""
                        except Exception:
                            meta = None
                    # Views without the 'metadata' box (e.g. Now Playing): collect the visible
                    # texts (playlist items, headings) so the track can still be identified.
                    if meta is None and time.monotonic() - last_scan > SCAN_EVERY:
                        last_scan = time.monotonic()
                        texts = self._scan_texts(auto, win)
                    if meta is not None:
                        texts = []
                    st["texts"] = texts
                    if grp is not None:
                        try:
                            names = {(c.Name or "").lower() for c in grp.GetChildren()}
                            if names & PAUSE_NAMES:
                                st["playing"] = True
                            elif names & PLAY_NAMES:
                                st["playing"] = False
                        except Exception:
                            grp = None
                    with self._lock:
                        target, self._pending_seek = self._pending_seek, None
                    if target is not None and seek is not None:
                        self._do_seek(auto, seek, target)
                        try:
                            st["position"] = parse_seconds(seek.GetValuePattern().Value)
                        except Exception:
                            pass
            except Exception:
                win = seek = posbox = meta = grp = None
            self._set(st)
            time.sleep(0.5)



# ---------------------------------------------------------------- Window and files
def find_hwnd() -> int | None:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value == PLAYERS["wmp"]["window_class"]:
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return found[0] if found else None


def open_audio_files() -> list[Path]:
    result: list[Path] = []
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").lower() != "wmplayer.exe":
            continue
        try:
            for f in proc.open_files():
                p = Path(f.path)
                if p.suffix.lower() in AUDIO_EXTS and p not in result:
                    result.append(p)
        except (psutil.AccessDenied, psutil.NoSuchProcess):
            pass
    return result


class Driver:
    """Interface used by wmp_smtc_bridge: poll() / command() / seek()."""

    player = "wmp"
    CAN_SEEK = True
    SMTC_FALLBACK = True   # when the UI gives no play state, ask WMP's own SMTC session
    DEBOUNCE = 2           # polls a play/pause change must persist

    def __init__(self) -> None:
        _apply_config()
        self.ui = WmpUi()
        self.selector = TrackSelector()
        self.duration = 0.0

    def poll(self, now: float) -> dict:
        self.ui.duration = self.duration
        st = self.ui.snapshot()
        files = open_audio_files()
        chosen = self.selector.update(files, st["metadata"], st["position"], now, st.get("texts", ()))
        return {"file": chosen, "playing": st["playing"], "position": st["position"],
                "reason": self.selector.reason}

    def command(self, name: str) -> None:
        cmd, hwnd = APPCOMMAND.get(name), find_hwnd()
        if cmd is not None and hwnd:
            user32.PostMessageW(hwnd, WM_APPCOMMAND, hwnd, cmd << 16)

    def seek(self, seconds: float) -> None:
        self.ui.request_seek(seconds)

    def exe_path(self) -> str | None:
        return None  # looked up in the registry by the caller
