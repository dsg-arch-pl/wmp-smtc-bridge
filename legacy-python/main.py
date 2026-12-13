"""
Single entry point of the packaged exe (wmp-smtc-bridge.exe). Also works as
`python main.py <mode>`.

Modes:
  (no arguments)   Double-click behaviour: install autostart and start the watcher,
                   or - when already installed - offer to uninstall / repair.
  --watch          Run the watcher (what the autostart entry launches).
  --bridge [id]    Run the bridge of one player (wmp, winamp, wacup, foobar2000, ...);
                   the watcher launches it while that player runs.
  --install        Add to autostart and Settings > Apps, start the watcher now.
  --uninstall      Remove autostart and stop running processes (no questions asked).
  --uninstall --confirm
                   The same with confirmation dialogs; this is what Settings > Apps runs.
  --launch <id> [path]
                   Open the player (used by the Start menu source shortcuts).
  --check-update [--auto]
                   Look for a newer release on GitHub (--auto: what the watcher runs).
  --status         Write status.txt (players, shortcuts, logs) and open it.
  --open-config    Create config.json from a template if missing and open it.
  --dump-ui        Save WMP's UI Automation tree to uia_dump.txt (for other languages or
                   views; start WMP in the view you want to dump).
  --self-test      Check that all bundled modules load (used by CI).
  --version, --help
"""
import json
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

from wmp_common import (
    APP_NAME, CONFIG_TEMPLATE, DATA_DIR, FROZEN, IDNO, IDYES, PLAYERS, __version__,
    find_player_exe, message_box, tr, ui_language,
)

USAGE = __doc__


def say(text: str, kind: str = "info") -> None:
    """Console output when there is a console, a message box in the windowed exe."""
    if sys.stdout is not None:
        print(text)
    else:
        message_box(text, kind)


def do_install() -> None:
    import wmp_watcher as w

    lnk = w.install()
    names = w.install_source_shortcuts()
    w.start_watcher_detached()
    say(tr("installed", lnk=lnk, data=DATA_DIR, names=", ".join(names) or "-"))


_DELETE_PS = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$ids=@($env:WMPB_PIDS -split ',' | Where-Object { $_ } | ForEach-Object { [int]$_ });"
    "if ($ids.Count) { Wait-Process -Id $ids -Timeout 60 };"   # the exe is locked until they end
    "for ($i=0; $i -lt 40; $i++) {"
    "  Remove-Item -LiteralPath $env:WMPB_EXE -Force;"
    "  if (-not (Test-Path -LiteralPath $env:WMPB_EXE)) { break };"
    "  Start-Sleep -Milliseconds 500 }"
)


def _delete_exe_and_data() -> None:
    """Removes the data folder now and the exe right after this program has ended (a running
    exe cannot delete itself). A hidden PowerShell waits for this process and its onefile
    bootloader parent, then deletes the file; there is no console window and no polling with
    ping. Only for the packaged exe: when running from source the 'data folder' is the
    program folder and is never touched."""
    import base64

    shutil.rmtree(DATA_DIR, ignore_errors=True)
    exe = Path(sys.executable).resolve()
    pids = {os.getpid()}
    try:  # a onefile exe is a bootloader (parent, same file) + the program; any other parent is not waited for
        import psutil

        parent = psutil.Process().parent()
        if parent and parent.exe() and Path(parent.exe()).resolve() == exe:
            pids.add(parent.pid)
    except Exception:  # noqa: BLE001
        pass
    env = dict(os.environ, WMPB_EXE=str(exe), WMPB_PIDS=",".join(str(p) for p in pids))
    subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
         "-ExecutionPolicy", "Bypass", "-EncodedCommand",
         base64.b64encode(_DELETE_PS.encode("utf-16-le")).decode("ascii")],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        close_fds=True, creationflags=0x08000000 | 0x00000200,  # CREATE_NO_WINDOW | NEW_PROCESS_GROUP
    )


def do_uninstall(confirm: bool = False, ask_delete: bool = False) -> None:
    import wmp_shortcuts
    import wmp_watcher as w

    if confirm and message_box(tr("confirm_uninstall"), "yesno") != IDYES:
        return
    n_shortcuts = len(list(wmp_shortcuts.folder().glob("*.lnk"))) if wmp_shortcuts.folder().exists() else 0
    removed = w.uninstall()
    killed = w.stop_running()
    delete = ask_delete and FROZEN and message_box(tr("delete_files", data=DATA_DIR), "yesno") == IDYES
    if delete:
        say(tr("files_deleted"))
        _delete_exe_and_data()
        return
    say(tr("uninstalled", removed=tr("yes") if removed else tr("not_installed"),
           shortcuts=n_shortcuts, killed=killed, data=DATA_DIR))


def do_toggle() -> None:
    """No arguments (double-click)."""
    import wmp_watcher as w

    if not w.is_installed():
        do_install()
        return
    answer = message_box(tr("already"), "yesnocancel")
    if answer == IDYES:
        do_uninstall(ask_delete=True)
    elif answer == IDNO:
        w.stop_running()
        do_install()
    # IDCANCEL: nothing


def do_launch(player: str, exe: str | None = None) -> None:
    """Opens the real player. Target of the Start menu shortcuts that name the media sources."""
    if player not in PLAYERS:
        say(f"Unknown player: {player}", "error")
        return
    if not (exe and os.path.isfile(exe)):
        exe = find_player_exe(player)
    if not exe:
        say(tr("launch_fail", player=PLAYERS[player]["name"]), "error")
        return
    os.startfile(exe)


def _open_in_notepad(path: Path) -> None:
    subprocess.Popen(["notepad.exe", str(path)])


def do_open_config() -> None:
    path = DATA_DIR / "config.json"
    if not path.exists():
        path.write_text(json.dumps(CONFIG_TEMPLATE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _open_in_notepad(path)


def do_status() -> None:
    import wmp_status

    path = DATA_DIR / "status.txt"
    path.write_text(wmp_status.build(), encoding="utf-8")
    _open_in_notepad(path)


def do_check_update(auto: bool) -> int:
    import wmp_update

    return wmp_update.check(auto)


def do_dump_ui() -> None:
    import wmp_uia_dump

    out = DATA_DIR / "uia_dump.txt"
    with open(out, "w", encoding="utf-8") as f:
        ok = wmp_uia_dump.dump(lambda line: print(line, file=f))
    say(tr("dump_ok", path=out) if ok else tr("dump_fail"), "info" if ok else "error")


def do_self_test() -> int:
    """Imports every dependency the way the exe will use them. Exit code 0 = OK."""
    lines, failed = [], False

    def check(name, fn):
        nonlocal failed
        try:
            fn()
            lines.append(f"OK    {name}")
        except Exception as e:  # noqa: BLE001
            failed = True
            lines.append(f"FAIL  {name}: {e!r}")

    check("winrt + bridge module", lambda: __import__("wmp_smtc_bridge"))
    check("winrt media.control (WMP fallback)",
          lambda: __import__("winrt.windows.media.control", fromlist=["x"]))
    check("mutagen + media module", lambda: __import__("wmp_media"))
    check("hashlib.blake2b (cover cache)", lambda: __import__("hashlib").blake2b(b"x"))
    check("psutil + WMP driver", lambda: __import__("wmp_player_wmp"))
    check("Winamp driver", lambda: __import__("wmp_player_winamp"))
    check("generic driver + selector", lambda: __import__("wmp_player_generic"))
    check("update checker", lambda: __import__("wmp_update"))
    check("status report", lambda: __import__("wmp_status"))
    check("watcher module", lambda: __import__("wmp_watcher"))
    check("shortcut helper", lambda: __import__("wmp_shortcuts"))

    def uia():
        import uiautomation as auto
        auto.GetRootControl()  # forces the COM client to initialise
    check("uiautomation (COM)", uia)

    lines.append(f"INFO  dialog language: {ui_language()}")
    (DATA_DIR / "self-test.txt").write_text(
        f"{APP_NAME} {__version__}\n" + "\n".join(lines) + "\n", encoding="utf-8")
    if sys.stdout is not None:
        print("\n".join(lines))
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    mode = argv[0].lower() if argv else ""
    try:
        if mode == "":
            do_toggle()
        elif mode == "--watch":
            import wmp_watcher
            wmp_watcher.watch()
        elif mode == "--bridge":
            import wmp_smtc_bridge
            wmp_smtc_bridge.run(argv[1].lower() if len(argv) > 1 else None)
        elif mode == "--launch":
            do_launch(argv[1].lower() if len(argv) > 1 else "wmp", argv[2] if len(argv) > 2 else None)
        elif mode == "--install":
            do_install()
        elif mode == "--uninstall":
            confirm = "--confirm" in argv[1:]
            do_uninstall(confirm=confirm, ask_delete=confirm)
        elif mode == "--check-update":
            return do_check_update("--auto" in argv[1:])
        elif mode == "--status":
            do_status()
        elif mode == "--open-config":
            do_open_config()
        elif mode == "--dump-ui":
            do_dump_ui()
        elif mode == "--self-test":
            return do_self_test()
        elif mode in ("--version", "-v"):
            say(f"{APP_NAME} {__version__}")
        else:
            say(USAGE)
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        err = traceback.format_exc()
        (DATA_DIR / "error.log").write_text(err, encoding="utf-8")
        say(tr("failed", err=err.splitlines()[-1], log=DATA_DIR / "error.log"), "error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
