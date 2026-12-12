"""
Generic driver for players without a usable control API (foobar2000, MusicBee, XMPlay and
anything added under "custom_players" in config.json).

What it can and cannot do:
  * what is playing: text of the player's main window title, parsed with `title_regex`;
    the audio file is found among the files the process has open (same selector as WMP),
    otherwise the title text alone is shown (no cover art, no length);
  * play / pause: no API, so it is guessed from the title (`paused_regex`); without that
    pattern "a title is shown" means "playing";
  * position: estimated (a timer that restarts on every new track). No seeking;
  * buttons: the player's command line (`cli`, e.g. foobar2000 /next) or WM_APPCOMMAND.

The title formats are the player's defaults or whatever the user configured, so the presets
may need a small change of `title_regex` in config.json (see `--status` for the titles seen).
"""
import ctypes
import os
import re
import subprocess
from ctypes import wintypes
from pathlib import Path

import psutil

from wmp_common import PLAYERS, player_exes
from wmp_media import AUDIO_EXTS
from wmp_selector import TrackSelector, parse_title

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_APPCOMMAND = 0x0319
APPCOMMAND = {"next": 11, "previous": 12, "play": 14, "pause": 14}  # 14 = play/pause toggle
GW_OWNER = 4
PROCESS_QUERY_LIMITED = 0x1000
CREATE_NO_WINDOW = 0x08000000

user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]


def _image_name(hwnd: int) -> tuple[str, str]:
    """(file name lower-case, full path) of the executable that owns a window."""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid.value)
    if not h:
        return "", ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower(), buf.value
        return "", ""
    finally:
        kernel32.CloseHandle(h)


def player_windows(exes) -> list[tuple[int, str, str]]:
    """Visible, un-owned top-level windows of the given executables: (hwnd, title, exe path).
    Dialogs and tool windows are owned windows, so the main window is what remains."""
    found: list[tuple[int, str, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, GW_OWNER):
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0:
                name, path = _image_name(hwnd)
                if name in exes:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(hwnd, buf, n + 1)
                    found.append((hwnd, buf.value, path))
        return True

    user32.EnumWindows(enum_proc, 0)
    return found


def open_audio_files(exes) -> list[Path]:
    result: list[Path] = []
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").lower() not in exes:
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

    SMTC_FALLBACK = False
    DEBOUNCE = 2
    CAN_SEEK = False

    def __init__(self, player: str) -> None:
        meta = PLAYERS[player]
        self.player = player
        self.duration = 0.0
        self._exes = set(player_exes(player))
        try:
            self._regex = re.compile(meta.get("title_regex") or r"^(?P<text>.+)$")
            self._paused = re.compile(meta["paused_regex"]) if meta.get("paused_regex") else None
        except re.error as e:
            raise SystemExit(f"Invalid title_regex / paused_regex for '{player}': {e}")
        self._cli = meta.get("cli") or {}
        self._selector = TrackSelector()
        self._hwnd = 0
        self._path: str | None = None

    def poll(self, now: float) -> dict:
        info = None
        for hwnd, title, path in player_windows(self._exes):
            self._path = path
            info = parse_title(self._regex, self._paused, title)
            if info:
                self._hwnd = hwnd
                break
            self._hwnd = self._hwnd or hwnd
        if not info:  # idle or stopped
            return {"file": None, "playing": None, "stopped": True, "position": None}

        files = open_audio_files(self._exes)
        extra = [x for x in (info["artist"], info["title"]) if x]
        chosen = self._selector.update(files, info["text"], None, now, extra)
        return {
            "file": chosen,
            "title": info["text"] if chosen is None else "",
            "title_hint": info["text"],
            "key": ("text", info["text"]),
            "playing": not info["paused"],
            "position": None,   # estimated by the bridge
            "reason": self._selector.reason or "window title",
        }

    def command(self, name: str) -> None:
        cli = self._cli.get(name)
        if cli and self._path:
            subprocess.Popen([self._path, cli], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            return
        cmd = APPCOMMAND.get(name)
        if cmd is not None and self._hwnd:
            user32.PostMessageW(self._hwnd, WM_APPCOMMAND, self._hwnd, cmd << 16)

    def seek(self, seconds: float) -> None:
        pass  # these players give no way to jump to a position

    def exe_path(self) -> str | None:
        if not self._path:
            for hwnd, _title, path in player_windows(self._exes):
                self._path = path
                break
        return self._path
