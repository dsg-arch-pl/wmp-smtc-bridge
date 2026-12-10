"""Dumps the UI Automation tree of the Windows Media Player window (diagnostics).

Use it to find the UI element names for your WMP language.
"""
import subprocess
import sys

try:
    import uiautomation as auto
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "uiautomation"])
    import uiautomation as auto

win = auto.WindowControl(searchDepth=1, ClassName="WMPlayerApp")
if not win.Exists(3, 1):
    sys.exit("WMP window not found (ClassName=WMPlayerApp). Start WMP and play a track.")

print("Window:", win.Name)
for ctrl, depth in auto.WalkControl(win, includeTop=True, maxDepth=12):
    value = ""
    try:
        p = ctrl.GetRangeValuePattern()
        if p:
            value += f" range={p.Value}/{p.Maximum}"
    except Exception:
        pass
    try:
        p = ctrl.GetValuePattern()
        if p:
            value += f" value={p.Value!r}"
    except Exception:
        pass
    print("  " * depth + f"[{ctrl.ControlTypeName}] name={ctrl.Name!r} class={ctrl.ClassName!r}{value}")
