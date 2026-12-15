# Changelog

## 2.0.0-beta.1 - 2026-12-13

The program is rewritten natively: plain C++ on the Windows API (C++/WinRT for SMTC), in `native/`. The Python version (1.x) moved to `legacy-python/` and stays available in the 1.x releases.

### Why
- **Memory:** watcher under 1 MB, a Winamp bridge about 12 MB (Python 1.2.0: about 15 MB and 28 MB private memory).
- **One native exe of about 0.6 MB (590 KB)** instead of a 26.7 MB self-extracting PyInstaller package: starts at once, nothing is unpacked, no packer for antivirus programs to flag, no runtime or packages bundled.
- Tags and cover art come from Windows itself (no tag library), the update check uses WinHTTP.

### Same as 1.3
- Winamp, WACUP, Windows Media Player, foobar2000, MusicBee, XMPlay and `custom_players`, each with its own SMTC source and Start menu shortcut; update check; Settings > Apps entry and confirmed uninstall (with optional deletion of the exe and data); `--status`, `--open-config`, `--check-update`, `--dump-ui`; Polish and English dialogs.
- **Compatible settings:** the same `config.json` and data folder as 1.x. `title_regex` / `paused_regex` keep the Python syntax (`(?P<name>...)`, a leading `(?i)`), translated for `std::regex`.
- Upgrading from 1.x: double-click the new exe and choose *repair*; it ends the old processes (same file name), takes over autostart, the Apps entry and the shortcuts.

### Better
- Winamp / WACUP: the window of the right executable is picked, so Winamp and WACUP can run side by side.
- WMP: controls are found by walking the **control view** of the UI Automation tree (as the Python version did), in one bounded walk (depth, number of elements, time) that is repeated only while something is missing; the transport buttons are read through the same view, so the play / pause state works. The texts of the window are collected in the same walk and only while the track is unknown, so WMP is not slowed down. The log line `WMP UI: ...` says which controls were found; `--dump-ui` writes the tree.
- No progress bar is published when the length of the track is unknown (a bar that is always full was misleading). Also fixed in `legacy-python/`.
- `--status` lists the audio files each running player holds open; `--self-test` checks the open-files API and the title patterns.
- Unit tests of the platform-independent core (track selector, title patterns, player table, JSON, versions) run on Linux in CI on every push.

- **Play / pause from Windows' audio session** (a player that makes sound has an active session): used for WMP when its transport buttons cannot be read (WMP hides or rebuilds its bottom bar) and for the generic players together with the title. Lost UI elements are dropped and searched for again; the log says why (`WMP UI: the seek slider stopped answering (0x...)`, minimized window).

### Known issues
- Winamp and WACUP are the tested paths. Windows Media Player and the generic players (foobar2000, MusicBee, XMPlay) are new code being verified on real installations.
- Generic players: estimated position, no seeking, cover art only when the playing file can be identified.

### Repository
- `native/` is the program, `legacy-python/` the 1.x sources, `docs/` the pictures, `tools/` the picture generators. Tags `v2.*` are built by *Build native (C++)*, tags `v1.*` by *Build Python exe (legacy 1.x)*.

## 1.3.0 - 2026-12-12

### Added
- **Update check:** about a minute after start and then once a day (`update_interval_hours`) a short-lived process asks the GitHub releases API for the latest release and shows a notice (*open page / later / skip this version*). Nothing is downloaded or installed automatically. `--check-update`, `"check_updates": false` to switch it off. No TLS stack is bundled: the request goes through the `curl.exe` that ships with Windows (PowerShell as a fallback).
- **Settings → Apps entry** (`HKCU`, no admin rights) created by install / repair and removed by uninstall. `--uninstall --confirm` (what *Uninstall* runs) asks for confirmation and offers to delete the exe, logs, settings and cache.
- **WACUP** (same message API as Winamp; the right window is chosen by the executable, so Winamp and WACUP can run side by side).
- **Generic mode** for players without a control API: **foobar2000**, **MusicBee**, **XMPlay** presets and `custom_players` in `config.json` (title regex, pause regex, command line per button). Position is estimated, there is no seeking (the SMTC seek range is disabled), pause is read from the title. Experimental.
- **Own icon** (bridge arch over equalizer bars, three drawings for 16-24 / 32-48 / 64-256 px) in the exe, in *Settings → Apps* and in the README; `tools/make_icon.py` also builds the GitHub social preview image.
- **README:** light before/after picture at the top (`docs/overview*.png`), Ko-fi button right under it, *Supported players*, *Adding a player or fixing a preset*, *Similar projects*. The technical diagram moved to *How it works* and shows the new players.
- `--status` (writes `status.txt` with players, shortcuts, window titles of generic players and recent log lines, opens it), `--open-config` (creates `config.json` from a template and opens it).
- Unit tests of the pure logic (`tests/`, 31 tests) run on Linux in CI before the exe is built; CI also runs on pushes to `main` and pull requests (the exe itself is still built for tags and on demand).

### Changed
- `PLAYERS` in `wmp_common.py` now has a `driver` and a list of executables per player; the watcher maps process names to players. The track selector moved to `wmp_selector.py` (shared by WMP and the generic mode).
- Start menu source shortcuts pass the player's path to `--launch`, so players unknown to the registry open too.
- `tools/measure.py` ignores unrelated processes and sums private memory.

### Fixed
- Presets can be tweaked in `custom_players` without repeating `exe`.

### Known issues
- After updating from 1.2.0 run the exe once and choose *repair* (adds the *Apps* entry).
- foobar2000, MusicBee and XMPlay presets were written from the players' documentation; title formats differ between setups, use `--status` and adjust `title_regex`.
- AIMP is not built in yet (its remote API needs verifying against the SDK); it can be added through `custom_players`.

## 1.2.0 - 2026-12-12

### Added
- **Classic Winamp support** (2.x / 5.x) through its documented message API: title, artist, album, cover art (tags of the playing file), play / pause / stopped state, exact position and length, previous / play-pause / next and exact seeking (`IPC_JUMPTOTIME`). No UI Automation, no mouse clicks. SMTC only: no taskbar thumbnail buttons and no Winamp plugin.
- **One bridge process per player**, each with its own AppUserModelID and source name (`WindowsMediaPlayer`, `Winamp`). The watcher starts and stops them independently. `--bridge [wmp|winamp]`, `bridge-winamp.log`.
- **Start menu shortcuts** (folder *WMP-SMTC Bridge*) carrying `System.AppUserModel.ID`, so Windows 11 shows the source name and icon instead of *Unknown app*. They open the real player (`--launch`), are created by install / repair / bridge start and removed by uninstall.
- **Polish dialogs** when Windows is Polish (`language` in `config.json`: `auto` / `pl` / `en`). Logs stay English. "No track" title follows the language.
- `config.json`: `language`, `players`, `source_names`, `start_menu_shortcuts`.
- `tools/measure.py` (small window with exe size and memory of the running processes), `build_exe.py --report`.

### Fixed
- **WMP *Now Playing* view** (single-track view): the bridge no longer depends on the library view's `metadata` box. When it is missing, the visible texts of the window are used to identify the track. Details for other skins: `--dump-ui` in that view.

### Changed
- Smaller exe and less memory: unused standard-library parts are excluded, each player loads only its own driver (Winamp does not load `uiautomation`, `comtypes` or `psutil`), `importlib.metadata` is only loaded when running from source, cover cache names use `blake2b` instead of `md5`.
- Code split into `wmp_smtc_bridge.py` (shared SMTC core), `wmp_player_wmp.py`, `wmp_player_winamp.py`, `wmp_media.py`, `wmp_shortcuts.py`.
- README shows the "how it works" diagram at the top (now with Winamp).

### Known issues
- After updating from 1.1.0 run the exe once and choose *repair*.
- The Start menu shortcut approach needs confirmation on all Windows 11 builds; please report if the flyout still says *Unknown app*.

## 1.1.0 - 2026-12-12

### Added
- **Standalone `wmp-smtc-bridge.exe`** (PyInstaller, no Python needed). Double-click to install, double-click again to uninstall or repair. Modes: `--watch`, `--bridge`, `--install`, `--uninstall`, `--dump-ui`, `--self-test`, `--version`.
- GitHub Actions workflow that builds the exe on every `v*` tag, runs a self-test and attaches the exe and `SHA256SUMS.txt` to the release.
- `config.json` in the data folder to override the WMP UI element names (other languages) and the "no track" title.
- Architecture diagram (EN/PL, SVG + PNG) in `docs/`, generated by `tools/make_diagram.py`.
- `build_exe.py` / `build.bat` for local builds, `RELEASING.md`, `main.py` entry point and `wmp_common.py` shared module.

### Fixed
- The display name `Windows Media Player` is now registered for the AppUserModelID in `HKCU` (removed again on uninstall). Apps that read it use it.
- Seeking no longer tries `SetValue` first (WMP always rejects it): faster and a cleaner log. Set `TRY_SET_VALUE = True` to bring it back.

### Known issues
- The Windows 11 media flyout still labels the source "Unknown app" (it ignores the registered name). Title, cover art, progress and controls work. Planned fix: 1.2.0.

### Changed
- Logs and the cover cache live in `%LOCALAPPDATA%\wmp-smtc-bridge\` when running the exe; logs are rotated at 1 MB.
- The bridge allows only one running instance; the watcher stops the whole process tree.

## 1.0.0 - 2026-12-10

First public release.

- Publishes legacy Windows Media Player state to SMTC: title, artist, album, cover art, play/pause and real playback position.
- Remote control from SMTC: play/pause, next, previous and seeking.
- Track identification based on WMP's own now-playing text, resistant to stale file handles and prefetching.
- Background watcher that starts and stops the bridge together with WMP; no console window.
- `install.bat` / `uninstall.bat`; autostart through the Startup folder (no admin rights).
- English comments, docstrings and log messages; `NO_TRACK_TITLE` and `__version__` constants.
- `wmp_uia_dump.py` helper for adapting UI element names to other WMP languages.
