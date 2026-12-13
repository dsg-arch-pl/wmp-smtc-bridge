"""
Starts a bridge in the background when Windows Media Player or Winamp starts and stops
it when that player is closed (one bridge process per player). No console windows.

Script usage:
    python wmp_watcher.py              # run the watcher (console, for testing)
    python wmp_watcher.py --install    # add to autostart (Startup folder)
    python wmp_watcher.py --uninstall  # remove from autostart
In the packaged exe the same functions are reached through wmp-smtc-bridge.exe
(--watch, --install, --uninstall) or by simply double-clicking it.
Logs: watcher.log and bridge.log (see DATA_DIR in wmp_common.py).
"""
import ctypes
import os
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

from wmp_common import (
    APP_NAME, DATA_DIR, FROZEN, PLAYERS, REPO, __version__, bridge_log_name, enabled_players,
    ensure_std_streams, find_player_exe, load_config, player_exes, rotate_log, source_name,
    unregister_app_id,
)

NAME = "WMPBridgeWatcher"
HERE = Path(__file__).resolve().parent
BRIDGE_SCRIPT = HERE / "wmp_smtc_bridge.py"
CHECK_INTERVAL = 2.0
CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
DEVNULL = subprocess.DEVNULL

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_mutex = None  # keep the handle so the mutex lives until the process exits


# ---------------------------------------------------------------- Commands
def pythonw() -> str:
    cand = Path(sys.executable).with_name("pythonw.exe")
    return str(cand if cand.exists() else sys.executable)


def watcher_command() -> list[str]:
    """Command line that runs the watcher (used for autostart and for starting it now)."""
    if FROZEN:
        return [sys.executable, "--watch"]
    return [pythonw(), str(Path(__file__).resolve())]


def bridge_command(player: str) -> list[str]:
    if FROZEN:
        return [sys.executable, "--bridge", player]
    return [pythonw(), "-u", str(BRIDGE_SCRIPT), "--player", player]


def _workdir() -> str:
    return str(Path(sys.executable).resolve().parent) if FROZEN else str(HERE)


def _child_env() -> dict:
    env = dict(os.environ)
    # a onefile exe started from another instance must be a fully independent copy
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


# ---------------------------------------------------------------- Autostart
def startup_shortcut() -> Path:
    return (Path(os.environ["APPDATA"])
            / "Microsoft/Windows/Start Menu/Programs/Startup" / "WMPBridgeWatcher.lnk")


def is_installed() -> bool:
    return startup_shortcut().exists()


def install_source_shortcuts() -> list[str]:
    """Start menu shortcuts that name the media sources in Windows 11. Returns the names."""
    import wmp_shortcuts

    names = []
    for player in enabled_players():
        exe = find_player_exe(player)
        if player == "wmp" or exe:  # the others: only when installed (the bridge adds them later)
            try:
                wmp_shortcuts.create(player, exe)
                names.append(source_name(player))
            except Exception as e:  # noqa: BLE001
                print(f"Could not create the {player} shortcut:", getattr(e, "stderr", b"") or e)
    return names


def install() -> Path:
    """Creates a shortcut in the Startup folder (no admin rights needed)."""
    lnk = startup_shortcut()
    cmd = watcher_command()

    def q(x) -> str:
        return "'" + str(x).replace("'", "''") + "'"

    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(" + q(lnk) + ");"
        "$s.TargetPath=" + q(cmd[0]) + ";"
        "$s.Arguments=" + q(subprocess.list2cmdline(cmd[1:])) + ";"
        "$s.WorkingDirectory=" + q(_workdir()) + ";"
        "$s.WindowStyle=7;"
        "$s.Save()"
    )
    subprocess.check_call(["powershell", "-NoProfile", "-Command", ps],
                          stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
                          creationflags=CREATE_NO_WINDOW)
    register_uninstall_entry()
    return lnk


# ---------------------------------------------------------------- Settings > Apps entry
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\WMP-SMTC-Bridge"


def uninstall_command() -> str:
    """What Settings > Apps runs for 'Uninstall'."""
    if FROZEN:
        return subprocess.list2cmdline([sys.executable, "--uninstall", "--confirm"])
    return subprocess.list2cmdline([pythonw(), str(HERE / "main.py"), "--uninstall", "--confirm"])


def register_uninstall_entry() -> bool:
    """Adds the program to Settings > Apps > Installed apps (HKCU: no admin rights needed)."""
    try:
        import winreg

        icon = (sys.executable if FROZEN else str(HERE.parent / "assets" / "icon.ico"))
        try:
            size_kb = int(Path(sys.executable).stat().st_size / 1024) if FROZEN else 0
        except OSError:
            size_kb = 0
        values = {
            "DisplayName": (winreg.REG_SZ, APP_NAME),
            "DisplayVersion": (winreg.REG_SZ, __version__),
            "Publisher": (winreg.REG_SZ, REPO.split("/")[0]),
            "DisplayIcon": (winreg.REG_SZ, icon),
            "InstallLocation": (winreg.REG_SZ, _workdir()),
            "InstallDate": (winreg.REG_SZ, time.strftime("%Y%m%d")),
            "UninstallString": (winreg.REG_SZ, uninstall_command()),
            "URLInfoAbout": (winreg.REG_SZ, f"https://github.com/{REPO}"),
            "HelpLink": (winreg.REG_SZ, f"https://github.com/{REPO}/issues"),
            "NoModify": (winreg.REG_DWORD, 1),
            "NoRepair": (winreg.REG_DWORD, 1),
        }
        if size_kb:
            values["EstimatedSize"] = (winreg.REG_DWORD, size_kb)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, winreg.KEY_SET_VALUE) as k:
            for name, (kind, val) in values.items():
                winreg.SetValueEx(k, name, 0, kind, val)
        return True
    except OSError:
        return False


def remove_uninstall_entry() -> bool:
    try:
        import winreg

        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
        return True
    except OSError:
        return False


def uninstall() -> bool:
    remove_uninstall_entry()
    for meta in PLAYERS.values():
        unregister_app_id(meta["app_id"])  # remove the registered media source names
    try:
        import wmp_shortcuts

        wmp_shortcuts.remove_all()
    except Exception:  # noqa: BLE001
        pass
    lnk = startup_shortcut()
    if lnk.exists():
        lnk.unlink()
        return True
    return False


def start_watcher_detached() -> None:
    """Starts the watcher right away, independent of the calling process."""
    subprocess.Popen(
        watcher_command(), stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
        cwd=_workdir(), env=_child_env(), close_fds=True,
        creationflags=CREATE_NO_WINDOW | DETACHED_PROCESS,
    )


def stop_running() -> int:
    """Kills running watcher/bridge processes (other than this one). Returns the count."""
    import psutil

    me = psutil.Process()
    keep = {me.pid}
    try:
        keep.update(p.pid for p in me.parents())  # onefile bootloader etc.
    except psutil.Error:
        pass
    my_exe = str(Path(sys.executable).resolve()).lower()
    killed = 0
    for p in psutil.process_iter(["pid", "exe", "cmdline"]):
        if p.info["pid"] in keep:
            continue
        try:
            if FROZEN:
                match = bool(p.info["exe"]) and str(Path(p.info["exe"]).resolve()).lower() == my_exe
            else:
                cl = " ".join(p.info["cmdline"] or [])
                match = "wmp_watcher.py" in cl or "wmp_smtc_bridge.py" in cl
            if match:
                p.kill()
                killed += 1
        except (psutil.Error, OSError):
            pass
    return killed


# ---------------------------------------------------------------- Processes (without tasklist)
class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE


def running_processes() -> set[str]:
    """Lower-case names of all running executables (one snapshot, no psutil, no tasklist)."""
    names: set[str] = set()
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return names
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            names.add(entry.szExeFile.lower())
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        return names
    finally:
        kernel32.CloseHandle(snap)


def single_instance() -> bool:
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, "Local\\WMPBridgeWatcherMutex")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def kill_tree(proc: subprocess.Popen) -> None:
    """Kills the process and its children (a onefile exe is a bootloader + child)."""
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                   stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
                   creationflags=CREATE_NO_WINDOW)


# ---------------------------------------------------------------- Bridge
def start_bridge(player: str) -> subprocess.Popen:
    log_path = DATA_DIR / bridge_log_name(player)
    rotate_log(log_path)
    log = open(log_path, "a", encoding="utf-8", buffering=1)
    try:
        log.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        return subprocess.Popen(
            bridge_command(player), stdin=DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            cwd=_workdir(), env=_child_env(), creationflags=CREATE_NO_WINDOW,
        )
    finally:
        log.close()  # the child has its own copy of the handle


def update_check_command() -> list[str]:
    if FROZEN:
        return [sys.executable, "--check-update", "--auto"]
    return [pythonw(), str(HERE / "main.py"), "--check-update", "--auto"]


def start_update_check() -> subprocess.Popen:
    """A short-lived separate process, so the watcher itself stays as small as it is."""
    return subprocess.Popen(
        update_check_command(), stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
        cwd=_workdir(), env=_child_env(), creationflags=CREATE_NO_WINDOW,
    )


def watch() -> None:
    """Main loop: runs one bridge per supported player while that player is running."""
    rotate_log(DATA_DIR / "watcher.log")
    ensure_std_streams("watcher.log")
    if not FROZEN and not BRIDGE_SCRIPT.exists():
        sys.exit(f"Not found: {BRIDGE_SCRIPT}")
    if not single_instance():
        sys.exit("The watcher is already running.")

    players = enabled_players()
    procs: dict[str, subprocess.Popen | None] = {p: None for p in players}
    updater: subprocess.Popen | None = None
    next_update = time.time() + 60  # first check shortly after start, then every N hours
    stamp = lambda: time.strftime("%H:%M:%S")  # noqa: E731
    print(f"[{stamp()}] Watcher running. Waiting for: "
          + ", ".join(PLAYERS[p]["name"] for p in players))
    try:
        while True:
            try:
                running = running_processes()
                for p in players:
                    proc = procs[p]
                    is_up = any(exe in running for exe in player_exes(p))
                    alive = proc is not None and proc.poll() is None
                    if is_up and not alive:
                        procs[p] = start_bridge(p)
                        print(f"[{stamp()}] {PLAYERS[p]['name']} started -> starting its bridge")
                    elif not is_up and alive:
                        kill_tree(proc)
                        procs[p] = None
                        print(f"[{stamp()}] {PLAYERS[p]['name']} closed -> bridge stopped")
                if time.time() >= next_update:
                    cfg = load_config()
                    hours = max(1.0, float(cfg.get("update_interval_hours", 24) or 24))
                    next_update = time.time() + hours * 3600
                    if cfg.get("check_updates", True) and (updater is None or updater.poll() is not None):
                        updater = start_update_check()
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            time.sleep(CHECK_INTERVAL)
    except KeyboardInterrupt:
        for proc in procs.values():
            if proc and proc.poll() is None:
                kill_tree(proc)


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--install" in argv:
        print("Added to startup:", install())
        print("Start menu sources:", ", ".join(install_source_shortcuts()) or "none")
    elif "--uninstall" in argv:
        print("Removed from startup." if uninstall() else "No startup entry found.")
    else:
        watch()


if __name__ == "__main__":
    main()
