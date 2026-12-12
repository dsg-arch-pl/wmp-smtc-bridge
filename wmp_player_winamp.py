"""
Classic Winamp (2.x / 5.x) and WACUP driver. Winamp has a documented message API (SDK wa_ipc.h),
so no UI Automation and no mouse clicks are needed: state and exact seeking come
straight from window messages. psutil, uiautomation and comtypes are not used.

  * window class "Winamp v1.x"
  * SendMessage(hwnd, WM_USER, data, IPC_xxx) for state, position, jump to time
  * IPC_GETPLAYLISTFILE returns a pointer INSIDE Winamp's memory: read with ReadProcessMemory
    (works from a 64-bit process into 32-bit Winamp)
  * WM_COMMAND for previous / play / pause / next
"""
import ctypes
import os
from ctypes import wintypes
from pathlib import Path

from wmp_common import PLAYERS, player_exes
from wmp_media import AUDIO_EXTS

WM_USER, WM_COMMAND = 0x400, 0x0111
IPC_GETVERSION = 0
IPC_ISPLAYING = 104       # 1 = playing, 3 = paused, 0 = stopped
IPC_GETOUTPUTTIME = 105   # wParam 0 = position (ms), 1 = length (s); -1 = unknown
IPC_JUMPTOTIME = 106      # wParam = ms
IPC_GETLISTPOS = 125
IPC_GETPLAYLISTFILE = 211
IPC_GETPLAYLISTTITLE = 212
IPC_GETPLAYLISTFILEW = 214  # Winamp 5.x only (Unicode)
CMD_PREV, CMD_PLAY, CMD_PAUSE, CMD_STOP, CMD_NEXT = 40044, 40045, 40046, 40047, 40048

SMTO_ABORTIFHUNG = 0x0002
PROCESS_VM_READ, PROCESS_QUERY_LIMITED = 0x0010, 0x1000

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.IsWindow.argtypes = [wintypes.HWND]
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                       wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = wintypes.LPARAM
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
kernel32.IsWow64Process.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]


class Driver:
    """Interface used by wmp_smtc_bridge: poll() / command() / seek()."""

    SMTC_FALLBACK = False
    DEBOUNCE = 1
    CAN_SEEK = True

    def __init__(self, player: str = "winamp") -> None:
        self.player = player
        self._class = PLAYERS[player]["window_class"]
        self._exes = set(player_exes(player))
        self.duration = 0.0  # unused: Winamp reports the length itself
        self._hwnd = 0
        self._proc = None
        self._wow64 = True
        self._version = 0
        self._exists: dict[str, bool] = {}

    # ------------------------------------------------------------ plumbing
    @staticmethod
    def _image_name(hwnd: int) -> str:
        """File name of the executable that owns a window (lower case)."""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid.value)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            kernel32.CloseHandle(h)

    def _locate(self) -> int:
        """Winamp, WACUP and other Winamp-compatible players share one window class:
        pick the window that belongs to THIS player's executable."""
        if self._hwnd and user32.IsWindow(self._hwnd):
            return self._hwnd
        hwnd = None
        while True:
            hwnd = user32.FindWindowExW(None, hwnd, self._class, None)
            if not hwnd:
                return 0
            if self._image_name(hwnd) in self._exes:
                return hwnd

    def _find(self) -> int:
        hwnd = self._locate()
        if hwnd != self._hwnd:
            self._close()
            self._hwnd = hwnd
            if hwnd:
                self._open(hwnd)
        return hwnd

    def _open(self, hwnd: int) -> None:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        self._proc = kernel32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED, False, pid.value) or None
        flag = wintypes.BOOL(1)
        if self._proc and kernel32.IsWow64Process(self._proc, ctypes.byref(flag)):
            self._wow64 = bool(flag.value)
        self._version = self._send(IPC_GETVERSION) or 0

    def _close(self) -> None:
        if self._proc:
            kernel32.CloseHandle(self._proc)
        self._proc = None
        self._hwnd = 0

    def _send(self, ipc: int, wparam: int = 0) -> int | None:
        """SendMessage(hwnd, WM_USER, wparam, ipc) with a timeout; None if Winamp hangs."""
        if not self._hwnd:
            return None
        res = ctypes.c_size_t(0)
        ok = user32.SendMessageTimeoutW(self._hwnd, WM_USER, wparam, ipc, SMTO_ABORTIFHUNG, 500,
                                        ctypes.byref(res))
        if not ok:
            return None
        v = res.value
        if v >= 1 << 63:       # sign-extended negative LRESULT (64-bit)
            v -= 1 << 64
        elif v == 0xFFFFFFFF:  # 32-bit -1
            v = -1
        return v

    def _read_cstr(self, addr: int, wide: bool = False) -> str:
        """Reads a NUL-terminated string from Winamp's memory."""
        if not self._proc or addr <= 0:
            return ""
        if self._wow64:
            addr &= 0xFFFFFFFF
        step, data = 128, b""
        while len(data) < 4096:
            n = step - (addr % step)  # stay inside one aligned block: never cross into unmapped pages
            buf = ctypes.create_string_buffer(n)
            got = ctypes.c_size_t(0)
            if not kernel32.ReadProcessMemory(self._proc, addr, buf, n, ctypes.byref(got)) or not got.value:
                break
            chunk = buf.raw[:got.value]
            data += chunk
            addr += got.value
            if wide:
                for i in range(0, len(data) - 1, 2):
                    if data[i:i + 2] == b"\0\0":
                        return data[:i].decode("utf-16-le", "replace")
            elif b"\0" in data:
                return data.split(b"\0", 1)[0].decode("mbcs", "replace")
        return ""

    def _is_file(self, path: str) -> bool:
        if path not in self._exists:
            if len(self._exists) > 500:
                self._exists.clear()
            self._exists[path] = os.path.isfile(path)
        return self._exists[path]

    # ------------------------------------------------------------ interface
    def poll(self, now: float) -> dict:
        if not self._find():
            return {"file": None, "playing": None, "position": None}
        status = self._send(IPC_ISPLAYING)
        if status is None:  # Winamp is busy: keep the previous state
            return {"file": None, "playing": None, "position": None, "busy": True}

        pos_ms = self._send(IPC_GETOUTPUTTIME, 0)
        length_s = self._send(IPC_GETOUTPUTTIME, 1)
        idx = self._send(IPC_GETLISTPOS) or 0

        path = ""
        if self._version >= 0x5000:  # Unicode name, Winamp 5.x
            addr = self._send(IPC_GETPLAYLISTFILEW, idx)
            path = self._read_cstr(addr, wide=True) if addr else ""
        if not path:
            addr = self._send(IPC_GETPLAYLISTFILE, idx)
            path = self._read_cstr(addr) if addr else ""
        taddr = self._send(IPC_GETPLAYLISTTITLE, idx)
        title = self._read_cstr(taddr) if taddr else ""

        file = Path(path) if path and self._is_file(path) and Path(path).suffix.lower() in AUDIO_EXTS else None
        return {
            "file": file,
            "title": title if file is None else "",       # stream / unreadable file: Winamp's own text
            "title_hint": title,                           # fallback when the file has no tags
            "key": (path or title) if (path or title) else None,
            "playing": status == 1,
            "stopped": status == 0,
            "position": max(pos_ms, 0) / 1000.0 if pos_ms is not None else None,
            "duration": float(length_s) if length_s and length_s > 0 else None,
            "reason": "Winamp IPC",
        }

    def command(self, name: str) -> None:
        if not self._find():
            return
        status = self._send(IPC_ISPLAYING)
        cmd = None
        if name == "next":
            cmd = CMD_NEXT
        elif name == "previous":
            cmd = CMD_PREV
        elif name == "play":
            # Winamp's Play restarts the track; resuming from pause is the (toggling) Pause command
            cmd = CMD_PAUSE if status == 3 else (CMD_PLAY if status == 0 else None)
        elif name == "pause":
            cmd = CMD_PAUSE if status == 1 else None
        if cmd:
            user32.PostMessageW(self._hwnd, WM_COMMAND, cmd, 0)

    def seek(self, seconds: float) -> None:
        if self._find():
            self._send(IPC_JUMPTOTIME, int(max(0.0, seconds) * 1000))

    def exe_path(self) -> str | None:
        """Full path of the running winamp.exe (for the shortcut icon)."""
        if not self._proc:
            return None
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(self._proc, 0, buf, ctypes.byref(size)):
            return buf.value
        return None
