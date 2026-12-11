"""Shared constants and helpers: players, configuration, UI language, registry, logs.

Kept deliberately light (stdlib + ctypes only): the always-running watcher imports it.
"""
import ctypes
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

__version__ = "1.2.0"
APP_NAME = "WMP-SMTC Bridge"
FROZEN = bool(getattr(sys, "frozen", False))  # True inside the PyInstaller exe

# Supported players. Each gets its own bridge process, AppUserModelID and source name,
# so the Windows media flyout never labels Winamp as Windows Media Player.
# An AppUserModelID must not contain spaces; the display name may.
PLAYERS = {
    "wmp": {
        "exe": "wmplayer.exe",
        "window_class": "WMPlayerApp",
        "app_id": "WindowsMediaPlayer",
        "name": "Windows Media Player",
    },
    "winamp": {
        "exe": "winamp.exe",
        "window_class": "Winamp v1.x",
        "app_id": "Winamp",
        "name": "Winamp",
    },
}

# Where logs, settings and the cover-art cache live. Next to the scripts when running
# from source; in %LOCALAPPDATA% for the exe (it may sit in a read-only folder).
if FROZEN:
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "wmp-smtc-bridge"
else:
    DATA_DIR = Path(__file__).resolve().parent
DATA_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- Configuration
@lru_cache(maxsize=1)
def load_config() -> dict:
    """<DATA_DIR>/config.json (all keys optional). Errors are reported, not fatal."""
    path = DATA_DIR / "config.json"
    if not path.exists():
        return {}
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError) as e:
        print(f"Ignoring {path}: {e}")
        return {}


def enabled_players() -> list[str]:
    """Players the watcher looks for. config.json: "players": ["wmp", "winamp"]."""
    wanted = load_config().get("players")
    if isinstance(wanted, list):
        return [p for p in PLAYERS if p in wanted]
    return list(PLAYERS)


def source_name(player: str) -> str:
    """Name shown as the media source. config.json: "source_names": {"winamp": "..."}."""
    names = load_config().get("source_names")
    if isinstance(names, dict) and str(names.get(player, "")).strip():
        return str(names[player]).strip()
    return PLAYERS[player]["name"]


def bridge_log_name(player: str) -> str:
    return "bridge.log" if player == "wmp" else f"bridge-{player}.log"


# ---------------------------------------------------------------- Language (dialogs only)
@lru_cache(maxsize=1)
def ui_language() -> str:
    """'pl' or 'en'. config.json "language": "pl" | "en" | "auto" (default)."""
    lang = str(load_config().get("language", "auto")).lower()
    if lang in TEXTS:
        return lang
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        if langid & 0x3FF == 0x15:  # LANG_POLISH
            return "pl"
    except Exception:  # noqa: BLE001
        pass
    return "en"


TEXTS = {
    "en": {
        "installed": "{app} {ver} is installed and running in the background.\n\n"
                     "It starts with Windows and connects Windows Media Player and Winamp "
                     "to the Windows media controls while the player is open.\n\n"
                     "Autostart entry: {lnk}\nSource names: {names}\nLogs: {data}\n\n"
                     "Run this program again to uninstall or repair.",
        "uninstalled": "{app} has been uninstalled.\n\n"
                       "Autostart entry removed: {removed}.\n"
                       "Start menu shortcuts removed: {shortcuts}.\n"
                       "Stopped processes: {killed}.\n\n"
                       "You can now delete the exe. Logs and cache stay in:\n{data}",
        "yes": "yes", "no": "no",
        "not_installed": "it was not installed",
        "already": "{app} is already installed.\n\n"
                   "Yes - uninstall (remove autostart and stop it)\n"
                   "No - repair (register this copy again and restart it)\n"
                   "Cancel - do nothing",
        "dump_ok": "UI dump saved to:\n{path}",
        "dump_fail": "Windows Media Player window not found.\n"
                     "Start WMP, play a track and try again.",
        "failed": "{app} failed:\n\n{err}\n\nDetails: {log}",
        "launch_fail": "{player} was not found on this computer.",
        "no_track": "No track",
    },
    "pl": {
        "installed": "{app} {ver} jest zainstalowany i działa w tle.\n\n"
                     "Uruchamia się razem z Windows i łączy Windows Media Player oraz Winampa "
                     "z kontrolkami multimediów Windows, gdy odtwarzacz jest otwarty.\n\n"
                     "Wpis autostartu: {lnk}\nNazwy źródeł: {names}\nLogi: {data}\n\n"
                     "Uruchom ten program ponownie, żeby odinstalować albo naprawić.",
        "uninstalled": "{app} został odinstalowany.\n\n"
                       "Usunięto wpis autostartu: {removed}.\n"
                       "Usunięto skróty z menu Start: {shortcuts}.\n"
                       "Zatrzymane procesy: {killed}.\n\n"
                       "Możesz teraz usunąć plik exe. Logi i pamięć podręczna zostają w:\n{data}",
        "yes": "tak", "no": "nie",
        "not_installed": "nie był zainstalowany",
        "already": "{app} jest już zainstalowany.\n\n"
                   "Tak - odinstaluj (usuń z autostartu i zatrzymaj)\n"
                   "Nie - napraw (zarejestruj tę kopię ponownie i uruchom od nowa)\n"
                   "Anuluj - nic nie rób",
        "dump_ok": "Zrzut interfejsu zapisano w:\n{path}",
        "dump_fail": "Nie znaleziono okna Windows Media Playera.\n"
                     "Uruchom WMP, włącz utwór i spróbuj ponownie.",
        "failed": "{app}: wystąpił błąd:\n\n{err}\n\nSzczegóły: {log}",
        "launch_fail": "Nie znaleziono programu {player} na tym komputerze.",
        "no_track": "Brak utworu",
    },
}


def tr(key: str, **kw) -> str:
    """Localised dialog text. Logs stay in English on purpose."""
    text = TEXTS[ui_language()].get(key) or TEXTS["en"][key]
    return text.format(app=APP_NAME, ver=__version__, **kw)


# ---------------------------------------------------------------- Logs and dialogs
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
        except Exception:  # noqa: BLE001
            pass


# MessageBoxW results
IDYES, IDNO, IDCANCEL = 6, 7, 2


def message_box(text: str, kind: str = "info") -> int:
    """kind: 'info' | 'error' | 'yesno' | 'yesnocancel'. Returns the button id.
    Button captions (Yes/No/Cancel) come from Windows itself, so they follow the system language."""
    flags = {"info": 0x40, "error": 0x10, "yesno": 0x24, "yesnocancel": 0x23}[kind]
    return ctypes.windll.user32.MessageBoxW(0, text, APP_NAME, flags | 0x10000)  # MB_SETFOREGROUND


# ---------------------------------------------------------------- Registry
def register_app_id(app_id: str, display_name: str) -> bool:
    """
    Registers a display name for an AppUserModelID in HKCU (no admin rights needed).
    Some apps show this name. The Windows 11 flyout uses the Start menu shortcut
    instead (see wmp_shortcuts.py).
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


def unregister_app_id(app_id: str) -> bool:
    try:
        import winreg

        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{app_id}")
        return True
    except OSError:
        return False


def find_player_exe(player: str) -> str | None:
    """Path of the installed player, or None."""
    exe = PLAYERS[player]["exe"]
    cands: list[Path] = []
    try:
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    cands.append(Path(winreg.QueryValue(k, None)))
            except OSError:
                pass
        if player == "winamp":
            try:  # the Winamp installer stores its folder as the default value
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Winamp") as k:
                    cands.append(Path(winreg.QueryValue(k, None)) / exe)
            except OSError:
                pass
    except ImportError:
        pass
    folder = "Windows Media Player" if player == "wmp" else "Winamp"
    for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        if os.environ.get(env):
            cands.append(Path(os.environ[env]) / folder / exe)
    for c in cands:
        try:
            c = Path(str(c).strip('"'))
            if c.is_file():
                return str(c)
        except OSError:
            pass
    return None
