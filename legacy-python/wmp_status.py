"""Plain-text status report (--status): what is installed, what is running, recent log lines.
Also shows the window titles of running generic players, to tune `title_regex` in config.json."""
import json
import platform
import sys

from wmp_common import (
    DATA_DIR, FROZEN, PLAYERS, __version__, bridge_log_name, find_player_exe, load_config,
    player_exes, source_name, ui_language,
)


def _tail(path, n=8) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-n:]
    except OSError:
        return ["(no log yet)"]


def build() -> str:
    import wmp_shortcuts
    import wmp_watcher as w

    out = [f"WMP-SMTC Bridge {__version__} ({'exe' if FROZEN else 'source'}), "
           f"Python {platform.python_version()}, {platform.platform()}",
           f"Data folder: {DATA_DIR}",
           f"Dialog language: {ui_language()}",
           f"Config: {'config.json present' if (DATA_DIR / 'config.json').exists() else 'defaults (no config.json)'}",
           f"Autostart entry: {'yes' if w.is_installed() else 'NO'}",
           ""]
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, w.UNINSTALL_KEY))
        out.append("Settings > Apps entry: yes")
    except (OSError, ImportError):
        out.append("Settings > Apps entry: NO")
    cfg = load_config()
    out.append(f"Update check: {'on' if cfg.get('check_updates', True) else 'off'}")
    try:
        out.append("Update state: " + json.dumps(json.loads((DATA_DIR / "update.json").read_text("utf-8"))))
    except (OSError, ValueError):
        out.append("Update state: never checked")
    out.append("")

    running = w.running_processes()
    out.append("Players:")
    for key, meta in PLAYERS.items():
        up = any(e in running for e in player_exes(key))
        lnk = wmp_shortcuts.shortcut_path(key)
        out.append(f"  {meta['name']} [{key}, {meta['driver']}]: "
                   f"{'RUNNING' if up else 'not running'}; "
                   f"installed at {find_player_exe(key) or 'not found'}; "
                   f"source name '{source_name(key)}', Start menu shortcut {'yes' if lnk.exists() else 'no'}")
        if up and meta["driver"] == "generic":
            try:
                import wmp_player_generic as g

                for _hwnd, title, _path in g.player_windows(set(player_exes(key))):
                    out.append(f"      window title seen: {title!r}")
            except Exception as e:  # noqa: BLE001
                out.append(f"      (could not read window titles: {e})")
    out.append("")
    for name in ("watcher.log", bridge_log_name("wmp"), bridge_log_name("winamp")):
        out.append(f"--- {name} (last lines) ---")
        out.extend(_tail(DATA_DIR / name))
    out.append("")
    out.append(f"Python: {sys.version.split()[0]}")
    return "\n".join(out) + "\n"
