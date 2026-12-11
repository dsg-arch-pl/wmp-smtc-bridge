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
from wmp_media import AUDIO_EXTS, read_tags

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


class TrackSelector:
    """
    Works out which file is really playing.

    WMP keeps handles open to many files (old ones, the queue, prefetch), so the
    handles are only a set of candidates. The decision is made from the text WMP
    shows in its UI (the 'metadata' field rotates: title / artist / album).

      * no current track: collect the texts seen during the last ~20 s and pick
        the file whose title unambiguously explains them; if only one file is
        open, take it;
      * current track set: change it only when the displayed TITLE matches exactly
        one other file and does not match the current one at all (2 polls in a row);
      * current file vanished from the handles (3 polls) or position > duration:
        start identifying from scratch.
    """

    OBS_TTL = 20.0     # s: how long observed texts are remembered
    CONFIRM = 2        # consecutive polls confirming a track change
    LOST_POLLS = 3     # consecutive polls without the file before it counts as lost
    SMALL_SET = 5      # with this many open files or fewer, "newest handle" is allowed
    SMALL_WAIT = 10    # ...but only after this many polls without identification

    def __init__(self) -> None:
        self.cache: dict[Path, dict] = {}
        self.first_seen: dict[Path, float] = {}
        self.current: Path | None = None
        self.reason = ""
        self.prev_pos: float | None = None
        self.obs: dict[str, float] = {}
        self.missing = 0
        self.cand: Path | None = None
        self.cand_n = 0
        self.unid_polls = 0
        self.last_report = -1e9

    @staticmethod
    def _n(x) -> str:
        return (x or "").strip().lower()

    def _tags(self, f: Path) -> dict:
        if f not in self.cache:
            self.cache[f] = read_tags(f)
        return self.cache[f]

    def _weight(self, f: Path, o: str) -> int:
        """3 = text is the file's title, 1 = artist or album, 0 = no match."""
        t = self._tags(f)
        if o in (self._n(t["title"]), self._n(f.stem),
                 self._n(f"{t['artist']} - {t['title']}")):
            return 3
        if o in (self._n(t["album"]), self._n(t["artist"])):
            return 1
        return 0

    def _identify(self, files, now) -> Path | None:
        for o, ts in list(self.obs.items()):
            if now - ts > self.OBS_TTL:
                del self.obs[o]
        if not self.obs:
            return None
        scores = sorted(
            ((sum(self._weight(f, o) for o in self.obs), f) for f in files),
            key=lambda x: x[0], reverse=True,
        )
        best = scores[0]
        if best[0] < 3:
            return None  # no title matches
        if len(scores) > 1 and scores[1][0] == best[0]:
            return None  # ambiguous
        return best[1]

    def _switch(self, f: Path, why: str) -> Path:
        self._tags(f)  # make sure there is a cache entry
        self.current = f
        self.reason = why
        self.cand, self.cand_n = None, 0
        self.unid_polls = 0
        self.missing = 0
        return f

    def update(self, files, meta, pos, now, extra=()) -> Path | None:
        m = self._n(meta)
        if m:
            self.obs[m] = now
        for t in extra:  # texts scanned from the window (no 'metadata' box in this view)
            t = self._n(t)
            if t:
                self.obs[t] = now

        # position reset = new track (or restart): forget old observations
        if pos is not None and self.prev_pos is not None and pos < 5 and self.prev_pos > pos + 3:
            self.obs = {k: now for k in ([m] if m else []) + [self._n(t) for t in extra if t]}
        if pos is not None:
            self.prev_pos = pos

        for f in list(self.first_seen):
            if f not in files:
                del self.first_seen[f]
        for f in files:
            self.first_seen.setdefault(f, now)

        if not files:
            self.missing += 1
            if self.missing >= self.LOST_POLLS:
                self.current = None
            return self.current

        cur = self.current
        if cur is not None and cur not in files:
            self.missing += 1
            if self.missing < self.LOST_POLLS:
                return cur  # handle briefly missing
            cur = self.current = None
        elif cur is not None:
            self.missing = 0
            dur = self._tags(cur)["duration"]
            if pos is not None and dur > 0 and pos > dur + 2:
                cur = self.current = None  # impossible: position greater than duration

        # --- no current track: identify it ---
        if cur is None:
            cand = self._identify(files, now)
            if cand:
                return self._switch(cand, "title from UI")
            if len(files) == 1:
                return self._switch(files[0], "only open file")
            self.unid_polls += 1
            if len(files) <= self.SMALL_SET and self.unid_polls >= self.SMALL_WAIT:
                return self._switch(max(files, key=lambda x: self.first_seen[x]),
                                    "newest handle (few files)")
            if self.obs and now - self.last_report > 30:
                self.last_report = now
                print(f"Track not identified. Texts seen in WMP: {sorted(self.obs)}; "
                      f"open files: {len(files)}")
            return None

        # --- there is a current track: change only on hard evidence ---
        if m:
            hits = [f for f in files if self._weight(f, m) == 3]
            if len(hits) == 1 and hits[0] != cur and self._weight(cur, m) == 0:
                if hits[0] == self.cand:
                    self.cand_n += 1
                else:
                    self.cand, self.cand_n = hits[0], 1
                if self.cand_n >= self.CONFIRM:
                    return self._switch(hits[0], f"WMP shows title '{m}'")
                return cur
        self.cand, self.cand_n = None, 0
        return cur


class Driver:
    """Interface used by wmp_smtc_bridge: poll() / command() / seek()."""

    player = "wmp"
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
