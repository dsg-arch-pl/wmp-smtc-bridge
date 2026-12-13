# Python version (1.x), kept for reference

This is the original Python implementation (PyInstaller exe, 1.0 to 1.3). The current program is the native C++
version in [`../native`](../native). Releases `v1.*` were built from this folder (workflow *Build Python exe (legacy 1.x)*).

Build and run from source: `build.bat` (exe), `install.bat` / `uninstall.bat` (from source), `python -m pytest -q tests`.
Settings and logs: next to the scripts when run from source, `%LOCALAPPDATA%\wmp-smtc-bridge\` for the exe - the same
folder and `config.json` the native version uses.
