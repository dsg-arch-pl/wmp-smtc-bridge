"""
Single entry point of the packaged exe (wmp-smtc-bridge.exe). Also works as
`python main.py <mode>`.

Modes:
  (no arguments)   Double-click behaviour: install autostart and start the watcher,
                   or - when already installed - offer to uninstall / repair.
  --watch          Run the watcher (what the autostart entry launches).
  --bridge         Run the bridge itself (the watcher launches it while WMP runs).
  --install        Add to autostart and start the watcher now.
  --uninstall      Remove autostart and stop running processes.
  --dump-ui        Save WMP's UI Automation tree to uia_dump.txt (for other languages).
  --self-test      Check that all bundled modules load (used by CI).
  --version, --help
"""
import sys
import traceback

from wmp_common import (
    APP_NAME, DATA_DIR, IDCANCEL, IDNO, IDYES, __version__, message_box,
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
    w.start_watcher_detached()
    say(f"{APP_NAME} {__version__} installed and running in the background.\n\n"
        "It starts automatically with Windows and bridges Windows Media Player to the "
        "Windows media controls while WMP is open.\n\n"
        f"Autostart entry: {lnk}\nLogs: {DATA_DIR}\n\n"
        "Run this program again to uninstall or repair.")


def do_uninstall() -> None:
    import wmp_watcher as w

    removed = w.uninstall()
    killed = w.stop_running()
    say(f"{APP_NAME} uninstalled.\n\n"
        f"Autostart entry removed: {'yes' if removed else 'it was not installed'}.\n"
        f"Stopped running processes: {killed}.\n\n"
        "You can now delete the exe. Logs and cache stay in:\n" + str(DATA_DIR))


def do_toggle() -> None:
    """No arguments (double-click)."""
    import wmp_watcher as w

    if not w.is_installed():
        do_install()
        return
    answer = message_box(
        f"{APP_NAME} is already installed.\n\n"
        "Yes - uninstall (remove autostart and stop it)\n"
        "No - repair (re-register this copy and restart it)\n"
        "Cancel - do nothing",
        "yesnocancel",
    )
    if answer == IDYES:
        do_uninstall()
    elif answer == IDNO:
        w.stop_running()
        do_install()
    # IDCANCEL: nothing


def do_dump_ui() -> None:
    import wmp_uia_dump

    out = DATA_DIR / "uia_dump.txt"
    with open(out, "w", encoding="utf-8") as f:
        ok = wmp_uia_dump.dump(lambda line: print(line, file=f))
    say(f"UI dump saved to:\n{out}" if ok else
        "WMP window not found. Start Windows Media Player, play a track and try again.",
        "info" if ok else "error")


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
    check("mutagen", lambda: __import__("mutagen"))
    check("psutil", lambda: __import__("psutil"))
    check("watcher module", lambda: __import__("wmp_watcher"))

    def uia():
        import uiautomation as auto
        auto.GetRootControl()  # forces the COM client to initialise
    check("uiautomation (COM)", uia)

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
            wmp_smtc_bridge.run()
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
        say(f"{APP_NAME} failed:\n\n{err.splitlines()[-1]}\n\nDetails: {DATA_DIR / 'error.log'}", "error")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
