"""
Bridge: legacy Windows Media Player -> modern SMTC (Windows.Media.Control).

  * position, play/pause and now-playing text: UI Automation of the WMP window (own thread)
  * track file: files open in wmplayer.exe (psutil), matched by the title shown in the UI
  * title / artist / album / duration / cover art: mutagen
  * buttons: WM_APPCOMMAND posted straight to the WMP window (no feedback loop)

The UI element names below are for the Polish WMP; for other languages edit the constants.
"""
import asyncio
import ctypes
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from datetime import timedelta
from pathlib import Path

from wmp_common import (
    APP_DISPLAY_NAME, APP_ID, DATA_DIR, FROZEN, __version__, ensure_std_streams, register_app_id,
)

# --- Configuration ---
AUTO_INSTALL = not FROZEN  # the packaged exe already bundles all dependencies
POLL_INTERVAL = 1.0
NO_TRACK_TITLE = "No track"  # title shown while no track is identified
TRY_SET_VALUE = False  # WMP rejects SetValue on its seek slider; keep off unless your build allows it
COVER_DIR = DATA_DIR / "_covers"  # APP_ID / APP_DISPLAY_NAME live in wmp_common.py
AUDIO_EXTS = {".mp3", ".flac", ".m4a", ".mp4", ".wma", ".ogg", ".opus", ".wav", ".aac"}
COVER_NAMES = ("cover.jpg", "folder.jpg", "album.jpg", "front.jpg", "cover.png", "folder.png")

# WMP UI element names (language-dependent; defaults are for the Polish WMP)
SEEK_NAMES = ("Szukaj", "Seek")
POS_NAMES = ("Pozycja bieżąca", "Current position")
PAUSE_NAMES = {"wstrzymaj", "pause"}   # button shown while WMP is PLAYING
PLAY_NAMES = {"odtwórz", "play"}       # button shown while WMP is paused


def _load_user_config() -> None:
    """Optional overrides from <DATA_DIR>/config.json (mainly for the packaged exe)."""
    global SEEK_NAMES, POS_NAMES, PAUSE_NAMES, PLAY_NAMES, NO_TRACK_TITLE
    path = DATA_DIR / "config.json"
    if not path.exists():
        return
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
        if "seek_names" in cfg:
            SEEK_NAMES = tuple(str(x) for x in cfg["seek_names"])
        if "pos_names" in cfg:
            POS_NAMES = tuple(str(x) for x in cfg["pos_names"])
        if "pause_names" in cfg:
            PAUSE_NAMES = {str(x).lower() for x in cfg["pause_names"]}
        if "play_names" in cfg:
            PLAY_NAMES = {str(x).lower() for x in cfg["play_names"]}
        if "no_track_title" in cfg:
            NO_TRACK_TITLE = str(cfg["no_track_title"])
        print(f"Loaded settings from {path}")
    except (OSError, ValueError, TypeError) as e:
        print(f"Ignoring {path}: {e}")


REQUIRED = {
    "winrt-runtime": "winrt.runtime",
    "winrt-Windows.Foundation": "winrt.windows.foundation",
    "winrt-Windows.Foundation.Collections": "winrt.windows.foundation.collections",
    "winrt-Windows.Media": "winrt.windows.media",
    "winrt-Windows.Media.Playback": "winrt.windows.media.playback",
    "winrt-Windows.Media.Control": "winrt.windows.media.control",
    "winrt-Windows.Storage": "winrt.windows.storage",
    "winrt-Windows.Storage.Streams": "winrt.windows.storage.streams",
    "mutagen": "mutagen",
    "psutil": "psutil",
    "uiautomation": "uiautomation",
}


def ensure_packages() -> None:
    # check installed pip packages (without importing their modules)
    missing = []
    for pkg in REQUIRED:
        try:
            importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            missing.append(pkg)
    if missing and AUTO_INSTALL:
        print("Installing:", ", ".join(missing))
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])


if not FROZEN:
    ensure_packages()

# NOTE: uiautomation is NOT imported here but inside the WmpUi thread,
# because comtypes initializes COM in the importing thread and would clash with winrt.

import psutil  # noqa: E402
from mutagen import File as MutagenFile  # noqa: E402
from mutagen.flac import FLAC  # noqa: E402
from mutagen.id3 import ID3  # noqa: E402
from mutagen.mp4 import MP4  # noqa: E402
from winrt.windows.media import (  # noqa: E402
    MediaPlaybackStatus,
    MediaPlaybackType,
    SystemMediaTransportControlsButton as Btn,
    SystemMediaTransportControlsTimelineProperties,
)
from winrt.windows.media.control import (  # noqa: E402
    GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as GStatus,
)
from winrt.windows.media.playback import MediaPlayer  # noqa: E402
from winrt.windows.storage import StorageFile  # noqa: E402
from winrt.windows.storage.streams import RandomAccessStreamReference  # noqa: E402

user32 = ctypes.windll.user32
WM_APPCOMMAND = 0x0319
APPCOMMAND = {Btn.NEXT: 11, Btn.PREVIOUS: 12, Btn.PLAY: 14, Btn.PAUSE: 14}


# ---------------------------------------------------------------- UI Automation (thread)
def parse_seconds(text: str) -> float:
    t = text.strip().replace(",", ".")
    if ":" in t:
        sec = 0.0
        for part in t.split(":"):
            sec = sec * 60 + float(part)
        return sec
    return float(t)


class WmpUi:
    """Reads position, play state and metadata from the WMP window in a separate thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = {"position": None, "playing": None, "metadata": ""}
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

    def _safe_run(self) -> None:
        try:
            self._run()
        except Exception as e:  # noqa: BLE001
            print("UI Automation thread stopped:", e)

    def _run(self) -> None:
        import uiautomation as auto

        win = seek = posbox = meta = grp = None
        while True:
            st = {"position": None, "playing": None, "metadata": ""}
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


# ---------------------------------------------------------------- WMP: window and files
def find_wmp_hwnd() -> int | None:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value == "WMPlayerApp":
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(enum_proc, 0)
    return found[0] if found else None


def send_to_wmp(button) -> None:
    cmd = APPCOMMAND.get(button)
    hwnd = find_wmp_hwnd()
    if cmd is not None and hwnd:
        user32.PostMessageW(hwnd, WM_APPCOMMAND, hwnd, cmd << 16)


def wmp_open_audio_files() -> list[Path]:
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


# ---------------------------------------------------------------- Metadata
def read_tags(path: Path) -> dict:
    info = {"title": path.stem, "artist": "", "album": "", "duration": 0.0}
    try:
        audio = MutagenFile(path, easy=True)
        if audio is not None:
            if audio.tags:
                for key in ("title", "artist", "album"):
                    vals = audio.tags.get(key)
                    if vals:
                        info[key] = str(vals[0])
            if getattr(audio, "info", None) and getattr(audio.info, "length", 0):
                info["duration"] = float(audio.info.length)
    except Exception:
        pass
    return info


def extract_cover(path: Path) -> Path | None:
    COVER_DIR.mkdir(exist_ok=True)
    out = COVER_DIR / (hashlib.md5(str(path).encode("utf-8")).hexdigest() + ".jpg")
    if out.exists():
        return out

    data = None
    try:
        audio = MutagenFile(path)
        if isinstance(audio, MP4) and audio.tags and "covr" in audio.tags:
            data = bytes(audio.tags["covr"][0])
        elif isinstance(audio, FLAC) and audio.pictures:
            data = audio.pictures[0].data
        else:
            try:
                for tag in ID3(path).values():
                    if getattr(tag, "FrameID", "") == "APIC":
                        data = bytes(tag.data)
                        break
            except Exception:
                pass
        if data:
            out.write_bytes(data)
            return out
    except Exception:
        pass

    for name in COVER_NAMES:
        cand = path.parent / name
        if cand.exists():
            return cand
    return None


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

    def update(self, files, meta, pos, now) -> Path | None:
        m = self._n(meta)
        if m:
            self.obs[m] = now

        # position reset = new track (or restart): forget old observations
        if pos is not None and self.prev_pos is not None and pos < 5 and self.prev_pos > pos + 3:
            self.obs = {m: now} if m else {}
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


async def set_thumbnail(updater, cover: Path | None) -> None:
    if cover and cover.exists():
        try:
            f = await StorageFile.get_file_from_path_async(str(cover.resolve()))
            updater.thumbnail = RandomAccessStreamReference.create_from_file(f)
            return
        except Exception:
            pass
    updater.thumbnail = None


# ---------------------------------------------------------------- Status from SMTC (fallback)
async def wmp_is_playing(manager) -> bool | None:
    try:
        for s in manager.get_sessions():
            app_id = (s.source_app_user_model_id or "").lower()
            if app_id == APP_ID.lower():
                continue  # our own bridge session
            if "wmplayer" in app_id or "autogenerated" in app_id:
                return s.get_playback_info().playback_status == GStatus.PLAYING
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- Timeline
def to_ts(sec: float) -> timedelta:
    return timedelta(seconds=max(0.0, float(sec)))


def update_timeline(smtc, pos: float, dur: float) -> None:
    try:
        dur = max(dur, pos, 1.0)
        pos = min(max(pos, 0.0), dur)
        t = SystemMediaTransportControlsTimelineProperties()
        t.start_time = to_ts(0)
        t.min_seek_time = to_ts(0)
        t.max_seek_time = to_ts(dur)
        t.end_time = to_ts(dur)
        t.position = to_ts(pos)
        smtc.update_timeline_properties(t)
    except Exception as e:
        print("Timeline error:", e)


# ---------------------------------------------------------------- Main loop
async def main() -> None:
    print(f"WMP -> SMTC bridge v{__version__} started. Press Ctrl+C to stop.")
    _load_user_config()
    ui = WmpUi()

    # Both must happen BEFORE the MediaPlayer is created: the explicit AppUserModelID
    # and its registered display name (otherwise Windows 11 shows "Unknown app").
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    if register_app_id(APP_ID, APP_DISPLAY_NAME):
        print(f"Media source name: {APP_DISPLAY_NAME}")
    else:
        print("Could not register the media source name in the registry")

    manager = await SessionManager.request_async()

    player = MediaPlayer()
    player.command_manager.is_enabled = False
    smtc = player.system_media_transport_controls
    smtc.is_enabled = True
    smtc.is_play_enabled = True
    smtc.is_pause_enabled = True
    smtc.is_next_enabled = True
    smtc.is_previous_enabled = True
    smtc.add_button_pressed(lambda sender, args: send_to_wmp(args.button))

    # seeking requested by other apps / devices
    def on_seek(sender, args):
        sec = args.requested_playback_position.total_seconds()
        print(f"SMTC: seek requested to {sec:.0f}s")
        ui.request_seek(sec)

    try:
        smtc.add_playback_position_change_requested(on_seek)
        print("Remote seeking: enabled")
    except Exception as e:  # noqa: BLE001
        print("Remote seeking unavailable:", e)

    selector = TrackSelector()
    current: Path | None = None
    info: dict = {}
    cover: Path | None = None
    pos = 0.0
    shown_track = object()   # sentinel: nothing sent yet
    shown_status = None
    stable_playing = True
    pending_playing = None
    pending_n = 0
    last_tick = time.monotonic()


    while True:
        now = time.monotonic()
        elapsed, last_tick = now - last_tick, now

        ui_state = ui.snapshot()
        files = await asyncio.to_thread(wmp_open_audio_files)

        chosen = await asyncio.to_thread(
            selector.update, files, ui_state["metadata"], ui_state["position"], now
        )
        if chosen != current:
            current = chosen
            if current:
                info = selector.cache[current]
                cover = await asyncio.to_thread(extract_cover, current)
                pos = 0.0
                print("Selected:", current.name, f"(reason: {selector.reason})")

        ui.duration = info["duration"] if current else 0.0

        # play state: WMP UI, then WMP's SMTC session, then the previous state;
        # a change must persist for 2 polls (no flicker)
        raw = ui_state["playing"]
        if raw is None:
            raw = await wmp_is_playing(manager)
        if raw is None:
            raw = stable_playing
        if raw != stable_playing:
            if raw == pending_playing:
                pending_n += 1
            else:
                pending_playing, pending_n = raw, 1
            if pending_n >= 2:
                stable_playing, pending_n = raw, 0
        else:
            pending_n = 0
        playing = stable_playing

        # position: real value from the UI, otherwise estimated
        if current:
            if ui_state["position"] is not None:
                pos = ui_state["position"]
            elif playing:
                pos += elapsed
            if info["duration"] > 0:
                pos = min(pos, info["duration"])
        else:
            pos = 0.0

        # metadata + cover art: ONLY when the track changes
        if current != shown_track:
            updater = smtc.display_updater
            updater.type = MediaPlaybackType.MUSIC
            if current:
                updater.music_properties.title = info["title"]
                updater.music_properties.artist = info["artist"]
                try:
                    updater.music_properties.album_title = info["album"]
                except Exception:
                    pass
                await set_thumbnail(updater, cover)
            else:
                updater.music_properties.title = NO_TRACK_TITLE
                updater.music_properties.artist = ""
                await set_thumbnail(updater, None)
            updater.update()
            shown_track = current
            shown_status = None
            if current:
                print(f"SMTC -> {info['artist']} - {info['title']}")

        # play/pause status: separate, without touching the metadata
        status = (MediaPlaybackStatus.STOPPED if not current
                  else MediaPlaybackStatus.PLAYING if playing
                  else MediaPlaybackStatus.PAUSED)
        if status != shown_status:
            smtc.playback_status = status
            shown_status = status
            if current:
                print("Status:", "playing" if playing else "paused")

        if current:
            update_timeline(smtc, pos, info["duration"])

        await asyncio.sleep(POLL_INTERVAL)


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateMutexW.restype = wintypes.HANDLE
_mutex = None  # keep the handle so the mutex lives until the process exits


def single_instance() -> bool:
    global _mutex
    _mutex = _k32.CreateMutexW(None, False, "Local\\WMPSmtcBridgeMutex")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def run() -> None:
    """Entry point for `python wmp_smtc_bridge.py` and for `wmp-smtc-bridge.exe --bridge`."""
    ensure_std_streams("bridge.log")
    if not single_instance():
        print("Another bridge instance is already running.")
        return
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBridge stopped.")


if __name__ == "__main__":
    run()
