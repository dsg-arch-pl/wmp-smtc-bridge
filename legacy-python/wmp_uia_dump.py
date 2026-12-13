"""Dumps the UI Automation tree of the Windows Media Player window (diagnostics).

Use it to find the UI element names for your WMP language.
"""
import subprocess
import sys


def dump(write=print) -> bool:
    """Writes the tree line by line through `write`. Returns False if WMP is not found."""
    import uiautomation as auto

    win = auto.WindowControl(searchDepth=1, ClassName="WMPlayerApp")
    if not win.Exists(3, 1):
        write("WMP window not found (ClassName=WMPlayerApp). Start WMP and play a track.")
        return False

    write(f"Window: {win.Name}")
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
        write("  " * depth + f"[{ctrl.ControlTypeName}] name={ctrl.Name!r} class={ctrl.ClassName!r}{value}")
    return True


def main() -> None:
    try:
        import uiautomation  # noqa: F401
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "uiautomation"])
    sys.exit(0 if dump() else 1)


if __name__ == "__main__":
    main()
