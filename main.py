"""
Single entry point of the packaged exe (wmp-smtc-bridge.exe). Also works as
`python main.py <mode>`.

Modes:
  (no arguments)   Double-click behaviour: install autostart and start the watcher,
                   or - when already installed - offer to uninstall / repair.
  --watch          Run the watcher (what the autostart entry launches).
  --bridge [wmp|winamp]
                   Run the bridge of one player (the watcher launches it while that
                   player runs).
  --install        Add to autostart and start the watcher now.
  --uninstall      Remove autostart and stop running processes.
  --launch <wmp|winamp>
                   Open the player (used by the Start menu source shortcuts).
  --dump-ui        Save WMP's UI Automation tree to uia_dump.txt (for other languages or
                   views; start WMP in the view you want to dump).
  --self-test      Check that all bundled modules load (used by CI).
  --version, --help
"""
import sys
import traceback

from wmp_common import (
    APP_NAME, DATA_DIR, IDNO, IDYES, PLAYERS, __version__,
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


def do_uninstall() -> None:
    import wmp_shortcuts
    import wmp_watcher as w

    n_shortcuts = len(list(wmp_shortcuts.folder().glob("*.lnk"))) if wmp_shortcuts.folder().exists() else 0
    removed = w.uninstall()
    killed = w.stop_running()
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
        do_uninstall()
    elif answer == IDNO:
        w.stop_running()
        do_install()
    # IDCANCEL: nothing


def do_launch(player: str) -> None:
    """Opens the real player. Target of the Start menu shortcuts that name the media sources."""
    import os

    if player not in PLAYERS:
        say(f"Unknown player: {player}", "error")
        return
    exe = find_player_exe(player)
    if not exe:
        say(tr("launch_fail", player=PLAYERS[player]["name"]), "error")
        return
    os.startfile(exe)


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
            do_launch(argv[1].lower() if len(argv) > 1 else "wmp")
        elif mode == "--install":
            do_install()
        elif mode == "--uninstall":
            do_uninstall()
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
