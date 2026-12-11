"""
Starts the bridge in the background when Windows Media Player starts and stops it
when WMP is closed. No console windows.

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

from wmp_common import DATA_DIR, FROZEN, ensure_std_streams, rotate_log, unregister_app_id

NAME = "WMPBridgeWatcher"
HERE = Path(__file__).resolve().parent
BRIDGE_SCRIPT = HERE / "wmp_smtc_bridge.py"
BRIDGE_LOG = DATA_DIR / "bridge.log"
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


def bridge_command() -> list[str]:
    if FROZEN:
        return [sys.executable, "--bridge"]
    return [pythonw(), "-u", str(BRIDGE_SCRIPT)]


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
    return lnk


def uninstall() -> bool:
    unregister_app_id()  # remove the registered media source name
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


def process_running(exe_name: str) -> bool:
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snap or snap == wintypes.HANDLE(-1).value:
        return False
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == exe_name:
                return True
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        return False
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
def start_bridge() -> subprocess.Popen:
    rotate_log(BRIDGE_LOG)
    log = open(BRIDGE_LOG, "a", encoding="utf-8", buffering=1)
    try:
        log.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        return subprocess.Popen(
            bridge_command(), stdin=DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            cwd=_workdir(), env=_child_env(), creationflags=CREATE_NO_WINDOW,
        )
    finally:
        log.close()  # the child has its own copy of the handle


def watch() -> None:
    """Main loop: runs the bridge while wmplayer.exe is running."""
    rotate_log(DATA_DIR / "watcher.log")
    ensure_std_streams("watcher.log")
    if not FROZEN and not BRIDGE_SCRIPT.exists():
        sys.exit(f"Not found: {BRIDGE_SCRIPT}")
    if not single_instance():
        sys.exit("The watcher is already running.")

    proc: subprocess.Popen | None = None
    print(f"[{time.strftime('%H:%M:%S')}] Watcher running. Waiting for Windows Media Player...")
    try:
        while True:
            try:
                running = process_running("wmplayer.exe")
                alive = proc is not None and proc.poll() is None
                if running and not alive:
                    proc = start_bridge()
                    print(f"[{time.strftime('%H:%M:%S')}] WMP started -> starting the bridge")
                elif not running and alive:
                    kill_tree(proc)
                    proc = None
                    print(f"[{time.strftime('%H:%M:%S')}] WMP closed -> bridge stopped")
            except Exception:
                traceback.print_exc()
            time.sleep(CHECK_INTERVAL)
    except KeyboardInterrupt:
        if proc and proc.poll() is None:
            kill_tree(proc)


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if "--install" in argv:
        print("Added to startup:", install())
    elif "--uninstall" in argv:
        print("Removed from startup." if uninstall() else "No startup entry found.")
    else:
        watch()


if __name__ == "__main__":
    main()
