# Changelog

## 1.0.0 - 2026-12-10

First public release.

- Publishes legacy Windows Media Player state to SMTC: title, artist, album, cover art, play/pause and real playback position.
- Remote control from SMTC: play/pause, next, previous and seeking.
- Track identification based on WMP's own now-playing text, resistant to stale file handles and prefetching.
- Background watcher that starts and stops the bridge together with WMP; no console window.
- `install.bat` / `uninstall.bat`; autostart through the Startup folder (no admin rights).
- English comments, docstrings and log messages; `NO_TRACK_TITLE` and `__version__` constants.
- `wmp_uia_dump.py` helper for adapting UI element names to other WMP languages.
