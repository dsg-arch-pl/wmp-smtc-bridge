"""
Start menu shortcuts that give each media source its name in Windows 11.

The Windows 11 media flyout does not read the registry DisplayName of an
AppUserModelID. It looks for a Start menu shortcut whose System.AppUserModel.ID
property equals the ID and shows that shortcut's name and icon. So for every
player we create:

    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\WMP-SMTC Bridge\\<source name>.lnk
        System.AppUserModel.ID = WindowsMediaPlayer | Winamp
        target = this program with --launch <player>  (opens the real player)
        icon   = the player's own exe

Because the shortcut just opens the player, an extra entry in Start search is harmless.
Created with PowerShell + a small C# snippet (IShellLinkW + IPropertyStore): no extra
Python packages, so the exe stays small.
"""
import base64
import os
import subprocess
import sys
from pathlib import Path

from wmp_common import DATA_DIR, FROZEN, PLAYERS, find_player_exe, source_name

FOLDER_NAME = "WMP-SMTC Bridge"
CREATE_NO_WINDOW = 0x08000000

_CSHARP = r"""
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class WmpBridgeLnk {
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder f, int c, IntPtr fd, uint fl);
        void GetIDList(out IntPtr p);
        void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder s, int c);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder s, int c);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder s, int c);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short h);
        void SetHotkey(short h);
        void GetShowCmd(out int s);
        void SetShowCmd(int s);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] System.Text.StringBuilder s, int c, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
        void Resolve(IntPtr hwnd, uint f);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint c);
        void GetAt(uint i, out PropertyKey k);
        void GetValue(ref PropertyKey k, out PropVariant v);
        void SetValue(ref PropertyKey k, ref PropVariant v);
        void Commit();
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PropertyKey { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct PropVariant { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }

    public static void Create(string lnk, string target, string args, string workdir,
                              string icon, string desc, string appId) {
        var link = (IShellLinkW)Activator.CreateInstance(
            Type.GetTypeFromCLSID(new Guid("00021401-0000-0000-C000-000000000046")));
        link.SetPath(target);
        link.SetArguments(args);
        link.SetWorkingDirectory(workdir);
        link.SetDescription(desc);
        if (!String.IsNullOrEmpty(icon)) link.SetIconLocation(icon, 0);

        var store = (IPropertyStore)link;
        var key = new PropertyKey { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        var pv = new PropVariant { vt = 31 /* VT_LPWSTR */, p = Marshal.StringToCoTaskMemUni(appId) };
        try { store.SetValue(ref key, ref pv); store.Commit(); }
        finally { Marshal.FreeCoTaskMem(pv.p); }

        ((IPersistFile)link).Save(lnk, true);
    }
}
"""

_PS = (
    "$ErrorActionPreference='Stop';"
    "$cs=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:WMPB_CS));"
    "Add-Type -TypeDefinition $cs -Language CSharp;"
    "[WmpBridgeLnk]::Create($env:WMPB_LNK,$env:WMPB_TARGET,$env:WMPB_ARGS,$env:WMPB_WORKDIR,"
    "$env:WMPB_ICON,$env:WMPB_DESC,$env:WMPB_APPID)"
)


def folder() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs" / FOLDER_NAME


def _safe_filename(name: str) -> str:
    bad = '<>:"/\\|?*'
    return "".join("_" if ch in bad else ch for ch in name).strip(" .") or "Media"


def shortcut_path(player: str) -> Path:
    return folder() / (_safe_filename(source_name(player)) + ".lnk")


def _launch_command(player: str, player_exe: str | None) -> tuple[str, str, str]:
    """(target, arguments, working dir) of the shortcut: this program with --launch.
    The player's own path is passed along, so players unknown to the registry still open."""
    extra = [player_exe] if player_exe else []
    if FROZEN:
        exe = Path(sys.executable).resolve()
        return str(exe), subprocess.list2cmdline(["--launch", player, *extra]), str(exe.parent)
    here = Path(__file__).resolve().parent
    pyw = Path(sys.executable).with_name("pythonw.exe")
    py = pyw if pyw.exists() else Path(sys.executable)
    return (str(py), subprocess.list2cmdline([str(here / "main.py"), "--launch", player, *extra]),
            str(here))


def create(player: str, player_exe: str | None = None) -> Path:
    """Creates (or overwrites) the source shortcut of one player."""
    lnk = shortcut_path(player)
    lnk.parent.mkdir(parents=True, exist_ok=True)
    # a renamed source (config.json) must not leave the old shortcut behind
    for old in lnk.parent.glob("*.lnk"):
        if old != lnk and _app_id_guess(old) == player:
            old.unlink(missing_ok=True)
    player_exe = player_exe or find_player_exe(player)
    target, args, workdir = _launch_command(player, player_exe)
    env = dict(os.environ,
               WMPB_CS=base64.b64encode(_CSHARP.encode("utf-8")).decode("ascii"),
               WMPB_LNK=str(lnk), WMPB_TARGET=target, WMPB_ARGS=args, WMPB_WORKDIR=workdir,
               WMPB_ICON=player_exe or "",
               WMPB_DESC=f"{PLAYERS[player]['name']} (WMP-SMTC Bridge)",
               WMPB_APPID=PLAYERS[player]["app_id"])
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-EncodedCommand", base64.b64encode(_PS.encode("utf-16-le")).decode("ascii")],
        env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL,
        creationflags=CREATE_NO_WINDOW, timeout=90,
    )
    _remember(lnk, player)
    return lnk


def ensure(player: str, player_exe: str | None = None) -> Path | None:
    """Creates the shortcut only if it is missing (called by the bridge at start)."""
    lnk = shortcut_path(player)
    if lnk.exists():
        return None
    return create(player, player_exe)


def remove_all() -> int:
    """Deletes the whole shortcut folder. Returns the number of removed shortcuts."""
    d = folder()
    if not d.exists():
        return 0
    n = 0
    for f in d.glob("*.lnk"):
        try:
            f.unlink()
            n += 1
        except OSError:
            pass
    _index().unlink(missing_ok=True)
    try:
        d.rmdir()
    except OSError:
        pass
    return n


# A tiny side file (in the data folder, NOT in the Start menu, where every file shows up)
# maps shortcut names to players, so a renamed source can be cleaned up.
def _index() -> Path:
    return DATA_DIR / "shortcuts.txt"


def _remember(lnk: Path, player: str) -> None:
    try:
        lines = [ln for ln in _index().read_text(encoding="utf-8").splitlines()
                 if ln and not ln.startswith(lnk.name + "\t")] if _index().exists() else []
        lines.append(f"{lnk.name}\t{player}")
        _index().write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def _app_id_guess(lnk: Path) -> str | None:
    try:
        for ln in _index().read_text(encoding="utf-8").splitlines():
            name, _, player = ln.partition("\t")
            if name == lnk.name:
                return player
    except OSError:
        pass
    return None
