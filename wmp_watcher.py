"""
Starts the bridge (wmp_smtc_bridge.py) in the background when Windows Media Player
starts and stops it when WMP is closed. No console windows.

Usage:
    python wmp_watcher.py              # run the watcher (console, for testing)
    python wmp_watcher.py --install    # add to autostart (Startup folder)
    python wmp_watcher.py --uninstall  # remove from autostart
The watcher and the bridge must be in the same folder.
Logs: watcher.log (watcher under pythonw) and bridge.log (bridge).
"""
import ctypes
import os
import subprocess
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

NAME = "WMPBridgeWatcher"
HERE = Path(__file__).resolve().parent
BRIDGE = HERE / "wmp_smtc_bridge.py"
BRIDGE_LOG = HERE / "bridge.log"
WATCHER_LOG = HERE / "watcher.log"
CHECK_INTERVAL = 2.0
CREATE_NO_WINDOW = 0x08000000

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_mutex = None  # keep the handle so the mutex lives until the process exits


# ---------------------------------------------------------------- Autostart
def pythonw() -> str:
    cand = Path(sys.executable).with_name("pythonw.exe")
    return str(cand if cand.exists() else sys.executable)


def startup_shortcut() -> Path:
    return (Path(os.environ["APPDATA"])
            / "Microsoft/Windows/Start Menu/Programs/Startup" / f"{NAME}.lnk")


def install() -> None:
    lnk = startup_shortcut()
    script = Path(__file__).resolve()

    def q(x) -> str:
        return "'" + str(x).replace("'", "''") + "'"

    ps = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(" + q(lnk) + ");"
        "$s.TargetPath=" + q(pythonw()) + ";"
        "$s.Arguments=" + q(f'"{script}"') + ";"
        "$s.WorkingDirectory=" + q(script.parent) + ";"
        "$s.WindowStyle=7;"
        "$s.Save()"
    )
    subprocess.check_call(["powershell", "-NoProfile", "-Command", ps],
                          creationflags=CREATE_NO_WINDOW)
    print("Added to startup:", lnk)


def uninstall() -> None:
    lnk = startup_shortcut()
    if lnk.exists():
        lnk.unlink()
        print("Removed from startup.")
    else:
        print("No startup entry found.")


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


# ---------------------------------------------------------------- Bridge
def start_bridge() -> subprocess.Popen:
    log = open(BRIDGE_LOG, "a", encoding="utf-8", buffering=1)
    log.write(f"\n--- start {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    return subprocess.Popen(
        [pythonw(), "-u", str(BRIDGE)],
        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        cwd=str(HERE), creationflags=CREATE_NO_WINDOW,
    )


def main() -> None:
    if "--install" in sys.argv:
        return install()
    if "--uninstall" in sys.argv:
        return uninstall()

    # pythonw has no console: send messages and errors to a log file
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(WATCHER_LOG, "a", encoding="utf-8", buffering=1)

    if not BRIDGE.exists():
        sys.exit(f"Not found: {BRIDGE}")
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
                    proc.terminate()
                    proc = None
                    print(f"[{time.strftime('%H:%M:%S')}] WMP closed -> bridge stopped")
            except Exception:
                traceback.print_exc()
            time.sleep(CHECK_INTERVAL)
    except KeyboardInterrupt:
        if proc and proc.poll() is None:
            proc.terminate()


if __name__ == "__main__":
    main()
