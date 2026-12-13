"""
Builds dist/wmp-smtc-bridge.exe with PyInstaller. Run on Windows:

    python -m pip install -r requirements.txt pyinstaller
    python build_exe.py            # single exe (default)
    python build_exe.py --onedir   # folder build: starts faster, fewer antivirus false positives
    python build_exe.py --report   # print the size of the result afterwards

The shared ../assets/icon.ico is used as the exe icon.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "wmp-smtc-bridge"

# Packages with compiled parts / data files that PyInstaller cannot discover on its own.
COLLECT_ALL = [
    "winrt.runtime",
    "winrt.windows.foundation",
    "winrt.windows.foundation.collections",
    "winrt.windows.media",
    "winrt.windows.media.playback",
    "winrt.windows.media.control",
    "winrt.windows.storage",
    "winrt.windows.storage.streams",
    "uiautomation",
    "comtypes",
]
COLLECT_SUBMODULES = ["mutagen"]  # one module per audio format, loaded dynamically
# Imported lazily (inside functions), so PyInstaller's static analysis would miss them.
HIDDEN = ["wmp_smtc_bridge", "wmp_watcher", "wmp_uia_dump", "wmp_media", "wmp_shortcuts",
          "wmp_player_wmp", "wmp_player_winamp", "wmp_player_generic", "wmp_selector",
          "wmp_update", "wmp_status", "psutil", "mutagen"]
# Standard-library and package parts the program never uses (smaller exe, less RAM).
# If a self-test fails after adding something here, remove it again.
EXCLUDE = [
    "tkinter", "_tkinter", "unittest", "pydoc", "pydoc_data", "doctest", "lib2to3", "distutils",
    "setuptools", "pip", "idlelib", "test", "sqlite3", "_sqlite3", "xmlrpc", "curses",
    "ssl", "_ssl", "_hashlib",  # blake2b (built in) replaces md5 for the cover cache
    "comtypes.test",
]


def main() -> int:
    onedir = "--onedir" in sys.argv
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onedir" if onedir else "--onefile",
        "--noconsole",
        "--name", NAME,
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        "--paths", str(ROOT),
    ]
    icon = ROOT.parent / "assets" / "icon.ico"
    if icon.exists():
        cmd += ["--icon", str(icon)]
    for pkg in COLLECT_ALL:
        cmd += ["--collect-all", pkg]
    for pkg in COLLECT_SUBMODULES:
        cmd += ["--collect-submodules", pkg]
    for mod in HIDDEN:
        cmd += ["--hidden-import", mod]
    for mod in EXCLUDE:
        cmd += ["--exclude-module", mod]
    cmd.append(str(ROOT / "main.py"))

    print(" ".join(cmd))
    code = subprocess.call(cmd, cwd=ROOT)
    if code == 0 and "--report" in sys.argv:
        target = ROOT / "dist" / (NAME if onedir else NAME + ".exe")
        size = (sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
                if target.is_dir() else target.stat().st_size)
        print(f"Result: {target}  {size / 1024 / 1024:.1f} MB")
    return code


if __name__ == "__main__":
    sys.exit(main())
