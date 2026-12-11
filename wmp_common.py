"""Shared constants and helpers for the bridge, the watcher and the exe entry point."""
import ctypes
import os
import sys
from pathlib import Path

__version__ = "1.1.0"
APP_NAME = "WMP-SMTC Bridge"

# How the media source appears in Windows media UIs (flyout, lock screen).
# An AppUserModelID must not contain spaces; the display name may.
APP_ID = "WindowsMediaPlayer"
APP_DISPLAY_NAME = "Windows Media Player"
FROZEN = bool(getattr(sys, "frozen", False))  # True inside the PyInstaller exe

# Where logs and the cover-art cache live. Next to the scripts when running from
# source; in %LOCALAPPDATA% for the exe (it may sit in a read-only folder).
if FROZEN:
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "wmp-smtc-bridge"
else:
    DATA_DIR = Path(__file__).resolve().parent
DATA_DIR.mkdir(parents=True, exist_ok=True)


def rotate_log(path: Path, max_bytes: int = 1_000_000) -> None:
    """Keeps log files small: moves an oversized log to <name>.old."""
    try:
        if path.exists() and path.stat().st_size > max_bytes:
            old = path.with_name(path.name + ".old")
            if old.exists():
                old.unlink()
            path.rename(old)
    except OSError:
        pass


def ensure_std_streams(log_name: str) -> None:
    """The windowed exe / pythonw may have no stdout/stderr: log to a file instead."""
    if sys.stdout is None or sys.stderr is None:
        f = open(DATA_DIR / log_name, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = f
        if sys.stderr is None:
            sys.stderr = f
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except Exception:
            pass


# MessageBoxW results
IDYES, IDNO, IDCANCEL = 6, 7, 2


def message_box(text: str, kind: str = "info") -> int:
    """kind: 'info' | 'error' | 'yesno' | 'yesnocancel'. Returns the button id."""
    flags = {"info": 0x40, "error": 0x10, "yesno": 0x24, "yesnocancel": 0x23}[kind]
    return ctypes.windll.user32.MessageBoxW(0, text, APP_NAME, flags)


def register_app_id(app_id: str = APP_ID, display_name: str = APP_DISPLAY_NAME) -> bool:
    """
    Registers a display name for our AppUserModelID in HKCU (no admin rights needed).
    Some apps show this name; the Windows 11 media flyout does not use it (known issue).
    """
    try:
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,
                                rf"Software\Classes\AppUserModelId\{app_id}",
                                0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, display_name)
            icon = DATA_DIR / "icon.ico"  # optional: drop an icon.ico here to show an icon
            if icon.exists():
                winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(icon))
        return True
    except OSError:
        return False


def unregister_app_id(app_id: str = APP_ID) -> bool:
    try:
        import winreg

        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{app_id}")
        return True
    except OSError:
        return False
