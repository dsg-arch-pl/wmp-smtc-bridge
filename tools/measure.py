"""
Measures what the program costs: exe size and memory of the running watcher / bridges.
Small GUI (tkinter); run it from source while the exe is installed and WMP / Winamp play.

    python tools/measure.py [path/to/wmp-smtc-bridge.exe]
"""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import psutil

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("wmp-smtc-bridge.exe", "python.exe", "pythonw.exe")


def exe_size(path: Path) -> str:
    if path.is_file():
        return f"{path.stat().st_size / 1024 / 1024:.1f} MB"
    if path.is_dir():
        total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
        return f"{total / 1024 / 1024:.1f} MB (folder)"
    return "not found"


def rows():
    """Only processes that belong to this program; the window itself is left out."""
    import os

    out = []
    me = os.getpid()
    for p in psutil.process_iter(["pid", "name", "cmdline", "memory_info", "ppid"]):
        try:
            if p.info["pid"] == me or (p.info["name"] or "").lower() not in NAMES:
                continue
            cl = " ".join(p.info["cmdline"] or [])
            low = cl.lower()
            if "measure.py" in low:
                continue
            if "--player" in cl:
                role = "bridge " + cl.split("--player")[-1].split()[0]
            elif "--bridge" in cl:
                parts = cl.split("--bridge")[-1].split()
                role = "bridge " + (parts[0] if parts else "(auto)")
            elif "--watch" in cl or "wmp_watcher" in low:
                role = "watcher"
            elif "--check-update" in cl:
                role = "update check"
            elif p.info["name"].lower() == "wmp-smtc-bridge.exe":
                role = "exe (other: dialog or the onefile bootloader)"
            else:
                continue  # an unrelated python.exe
            mi = p.info["memory_info"]
            private = getattr(mi, "private", None)
            out.append((p.info["pid"], p.info["ppid"], role, mi.rss / 1024 / 1024,
                        private / 1024 / 1024 if private else 0.0))
        except (psutil.Error, OSError):
            pass
    return out


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "wmp-smtc-bridge.exe"
    win = tk.Tk()
    win.title("WMP-SMTC Bridge - measurements")
    size = tk.StringVar()
    total = tk.StringVar()
    ttk.Label(win, textvariable=size, padding=8).pack(anchor="w")
    tree = ttk.Treeview(win, columns=("pid", "ppid", "role", "ws", "priv"), show="headings", height=8)
    for col, title, w in (("pid", "PID", 70), ("ppid", "parent", 70), ("role", "role", 200),
                          ("ws", "working set MB", 110), ("priv", "private MB", 90)):
        tree.heading(col, text=title)
        tree.column(col, width=w)
    tree.pack(fill="both", expand=True, padx=8)
    ttk.Label(win, textvariable=total, padding=8).pack(anchor="w")

    def refresh() -> None:
        size.set(f"{target}: {exe_size(target)}")
        tree.delete(*tree.get_children())
        data = rows()
        for r in data:
            tree.insert("", "end", values=(r[0], r[1], r[2], f"{r[3]:.1f}", f"{r[4]:.1f}"))
        total.set(f"Sum: working sets {sum(r[3] for r in data):.1f} MB, "
                  f"private memory {sum(r[4] for r in data):.1f} MB "
                  "(a onefile exe is two processes: bootloader + program)")
        win.after(3000, refresh)

    ttk.Button(win, text="Refresh", command=refresh).pack(pady=6)
    refresh()
    win.mainloop()


if __name__ == "__main__":
    main()
