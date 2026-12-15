# WMP-SMTC Bridge, native C++ version (work in progress)

A rewrite of the Python program in plain C++ on the Windows API (C++/WinRT for SMTC).
Goal: an exe of about 1 MB and a few MB of RAM per process instead of ~27 MB and 20-70 MB.
The Python version in the repository root stays the supported release until this one
reaches the same feature set.

## Status: 2.0.0-beta.1

| Part | State |
|---|---|
| Winamp and WACUP bridge, SMTC, watcher, install / uninstall, source shortcuts, Settings > Apps, dialogs | built and tested |
| Windows Media Player (UI Automation + open files, library and Now Playing views, seeking by a click on the bar) | written, being verified (see `WMP UI:` in `bridge.log`) |
| Generic players: foobar2000, MusicBee, XMPlay, `custom_players` | written, being verified (see `--status`) |
| Update check (WinHTTP), `--status`, `--open-config`, `--check-update`, `--dump-ui` | written, being verified |

## Build (Visual Studio 2022 with the "Desktop development with C++" workload)

Either run `native\build.bat` from an *x64 Native Tools Command Prompt for VS 2022*,
or open the `native` folder in Visual Studio (*File > Open > Folder*) and build the
`wmp-smtc-bridge` target in the **Release** configuration (list at the top: `x64-Release`; the default is Debug and gives an exe about four times larger). The result is
`native\build\Release\wmp-smtc-bridge.exe` (a static C runtime: nothing else to copy).

Check it:

```bat
wmp-smtc-bridge.exe --self-test
```

The report is written to `%LOCALAPPDATA%\wmp-smtc-bridge-native\self-test.txt`.
The pure helpers have plain tests: `ctest --test-dir native\build -C Release` (or run `util_tests.exe`).

## Try it with Winamp

While this version is developed, everything it creates carries the suffix `-native`
(data folder `%LOCALAPPDATA%\wmp-smtc-bridge-native`, its own autostart and Apps entries, mutexes),
so it can sit next to the Python version. Both would publish a session for the same player,
though, so **stop the Python watcher first** (double-click the Python exe and choose uninstall,
or end its processes in Task Manager).

1. Start Winamp and play a track.
2. Run `wmp-smtc-bridge.exe --bridge winamp` (no window appears).
3. Open the Windows media flyout (volume or media keys): title, artist, cover and the progress bar
   should show; play/pause, next/previous and seeking should work.
4. Log: `%LOCALAPPDATA%\wmp-smtc-bridge-native\bridge-winamp.log`. End the bridge in Task Manager.
5. For the full flow double-click the exe (installs autostart + watcher), then start and close Winamp.

`-DWMPB_FINAL=ON` (CMake option `WMPB_FINAL`) drops the suffix; the release workflow does that for tags `v2.*`.

## Layout

```
src/util.*        pure helpers: strings, paths, versions, JSON reader   (tested on any OS)
src/common.*      paths, config.json, language and texts, log, dialogs, registry
src/players.*     the player table, source names, installed-player lookup
src/driver.*       the driver interface and the factory
src/winamp.*      Winamp / WACUP driver: window messages + ReadProcessMemory
src/wmp.*         Windows Media Player driver: UI Automation thread + selector
src/generic.*     foobar2000 / MusicBee / XMPlay / custom players: window title + open files
src/openfiles.*   which audio files a process holds open (handle table + DuplicateHandle)
src/selector.*    which of the open files is playing (pure logic, tested on any OS)
src/titles.*      title patterns, Python regex flavour converted for std::regex (pure, tested)
src/playerdefs.*  the player table and custom_players merging (pure, tested)
src/update.*      update check against GitHub (WinHTTP)
src/status.*      --status report and --open-config
src/media.*       tags and cover art through WinRT (no tag library)
src/bridge.*      the SMTC session of one player
src/shortcuts.*   Start menu source shortcuts with the AppUserModelID
src/install.*     autostart, Settings > Apps entry, uninstall, self-delete
src/watcher.*     starts / stops one bridge process per running player
src/main.cpp      command line
```
