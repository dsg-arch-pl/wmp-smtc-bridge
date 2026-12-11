"""
Builds dist/wmp-smtc-bridge.exe with PyInstaller. Run on Windows:

    python -m pip install -r requirements.txt pyinstaller
    python build_exe.py            # single exe (default)
    python build_exe.py --onedir   # folder build: starts faster, fewer antivirus false positives

An optional assets/icon.ico is used as the exe icon.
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
HIDDEN = ["wmp_smtc_bridge", "wmp_watcher", "wmp_uia_dump", "psutil", "mutagen"]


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
    icon = ROOT / "assets" / "icon.ico"
    if icon.exists():
        cmd += ["--icon", str(icon)]
    for pkg in COLLECT_ALL:
        cmd += ["--collect-all", pkg]
    for pkg in COLLECT_SUBMODULES:
        cmd += ["--collect-submodules", pkg]
    for mod in HIDDEN:
        cmd += ["--hidden-import", mod]
    cmd.append(str(ROOT / "main.py"))

    print(" ".join(cmd))
    return subprocess.call(cmd, cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
