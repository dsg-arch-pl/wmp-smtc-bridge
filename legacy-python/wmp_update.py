"""
Update check against the latest GitHub release. Stdlib only.

The request is a plain GET of the public releases API: nothing about the user or the
computer is sent. It is made with the curl.exe that ships with Windows 10/11 (or, failing
that, PowerShell), so no TLS stack has to be bundled in the exe. Nothing is downloaded or
installed automatically: the dialog only opens the release page.

    --check-update          manual check, always shows a result
    --check-update --auto   what the watcher runs: once per interval, silent unless news
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from wmp_common import (
    DATA_DIR, IDNO, IDYES, REPO, __version__, load_config, message_box, tr,
)

API = f"https://api.github.com/repos/{REPO}/releases/latest"
STATE = DATA_DIR / "update.json"
LOG = DATA_DIR / "update.log"
CREATE_NO_WINDOW = 0x08000000


# ---------------------------------------------------------------- pure logic (unit-tested)
def parse_version(text: str) -> tuple[int, ...]:
    """'v1.3.0' -> (1, 3, 0). Anything after the numbers (e.g. '-rc1') is ignored."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def parse_release(body: str) -> dict | None:
    """{'version', 'url'} from the API answer; None when it is not a usable release."""
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    version = str(data.get("tag_name") or "").lstrip("vV")
    url = str(data.get("html_url") or "")
    if not parse_version(version) or not url.startswith(f"https://github.com/{REPO}/"):
        return None
    return {"version": version, "url": url}


# ---------------------------------------------------------------- network
def _run(cmd: list[str]) -> str:
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise RuntimeError((out.stderr or f"exit code {out.returncode}").strip()[:300])
    return out.stdout


def fetch_latest() -> dict:
    ua = f"wmp-smtc-bridge/{__version__}"
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    curl = system32 / "curl.exe"
    if curl.exists():
        body = _run([str(curl), "-fsSL", "--max-time", "15", "-H", "Accept: application/vnd.github+json",
                     "-A", ua, API])
    else:
        ps = (f"[Net.ServicePointManager]::SecurityProtocol='Tls12';"
              f"(Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 -Headers @{{'User-Agent'='{ua}'}} "
              f"'{API}').Content")
        body = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
    release = parse_release(body)
    if not release:
        raise RuntimeError("no usable release in the answer")
    return release


# ---------------------------------------------------------------- state and dialogs
def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    try:
        STATE.write_text(json.dumps(state, indent=1), encoding="utf-8")
    except OSError:
        pass


def _log(text: str) -> None:
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    except OSError:
        pass


def check(auto: bool) -> int:
    """Returns 0 when the check worked (whatever the result), 1 when it failed."""
    cfg = load_config()
    state = _load_state()
    if auto:
        hours = max(1.0, float(cfg.get("update_interval_hours", 24) or 24))
        if not cfg.get("check_updates", True) or time.time() - state.get("last_check", 0) < hours * 3600:
            return 0
    try:
        latest = fetch_latest()
    except Exception as e:  # noqa: BLE001
        _log(f"check failed: {e}")
        if not auto:
            message_box(tr("update_fail", log=LOG), "error")
        return 1
    state.update(last_check=time.time(), latest=latest["version"])
    _save_state(state)

    if not is_newer(latest["version"], __version__):
        if not auto:
            message_box(tr("update_none"), "info")
        return 0
    if auto and state.get("skipped") == latest["version"]:
        return 0
    answer = message_box(tr("update_available", new=latest["version"]), "yesnocancel")
    if answer == IDYES:
        os.startfile(latest["url"])
    elif answer != IDNO:  # Cancel: do not ask again for this version
        state["skipped"] = latest["version"]
        _save_state(state)
    return 0
