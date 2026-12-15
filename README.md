[![WMP-SMTC Bridge: before and after](docs/overview.png)](docs/overview.png)

<p align="center">
  <a href="https://ko-fi.com/dsg_pl"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support me on Ko-fi"></a>
</p>

# <img src="docs/icon.png" alt="" height="40" align="absmiddle"> WMP → SMTC Bridge

🇬🇧 English · [🇵🇱 Polski](README.pl.md)

Show what **legacy Windows Media Player** (`wmplayer.exe`), **classic Winamp**, **WACUP** or another old music player (**foobar2000, MusicBee, XMPlay**) is playing — title, artist, album, cover art and a live progress bar — in the modern Windows media controls, and control the player back (play/pause, next/previous, seek where the player allows it).

Old players give Windows nothing, or an empty auto-generated media session (it even shows up as *"Unknown app"* with no metadata). This small background program reads the player's state and publishes a proper **System Media Transport Controls (SMTC)** session, so everything that reads SMTC sees real data: the Windows 11 media flyout and lock screen, dashboards, remote-control apps, your phone.

> **Version 2 is a native rewrite.** Plain C++ on the Windows API instead of Python: one tiny exe, a fraction of the memory, no unpacking at start. The Python version (1.x) is kept in [`legacy-python/`](legacy-python/) and in the 1.x releases. **2.0.0-beta.1:** Winamp and WACUP are tested; Windows Media Player and the generic players (foobar2000, MusicBee, XMPlay) are new code and still being verified, see *Known issues*.

## Why the native version

| | Python version (1.x) | **Native version (2.x)** |
|---|---|---|
| Memory, watcher | about 15 MB private (30 MB working set) | **under 1 MB** |
| Memory, one bridge (Winamp) | about 28 MB private (60 MB working set) | **about 12 MB** |
| Total with Winamp running | about 43 MB private (about 90 MB working set) | **about 13 MB** |
| The file | 26.7 MB, a self-extracting PyInstaller package | **a single native exe of about 0.6 MB (590 KB)** |
| Start | unpacks itself into a temp folder every time | **starts at once**, nothing is unpacked |
| Antivirus | packed Python programs are often flagged | plain native code, **no packer** |
| Dependencies | Python runtime and about ten packages bundled | **none**: static C runtime, only Windows' own components |
| Tags and cover art | `mutagen` | Windows' own music properties and thumbnails: **no tag library** |
| Update check | needs `curl.exe` | built in (WinHTTP) |

*Memory numbers were measured on the author's PC with Task Manager (native, a development build: the release build is not larger) and `tools/measure.py` (Python 1.2.0).*

More that comes with it: exact seeking in Winamp and WACUP, a Windows Media Player reader with strictly bounded UI scans, regular expressions in `config.json` that are **compatible with the Python version's**, a tested core (the track selector, title patterns, player table and JSON reader have unit tests that run on every push), and the same data folder and settings as 1.x, so upgrading keeps your configuration.

## Features

- Title, artist, album, **cover art** (embedded or `cover.jpg` / `folder.jpg` next to the file), **live progress bar**
- Control from the Windows media flyout, the lock screen, media keys and remote apps: play/pause, next/previous and **seeking** (exact in Winamp / WACUP, a click on the bar in WMP)
- **Each player is its own media source** with its own name (*Windows Media Player*, *Winamp*, …) via a Start menu shortcut, so Windows 11 shows it instead of *"Unknown app"*
- Several players at once, each with its own session
- Starts and stops with the player; runs silently in the background (no window, no admin rights)
- Install, repair and uninstall by double-clicking the exe; listed in **Settings → Apps**, where *Uninstall* asks for confirmation and can delete the exe, logs and settings too
- **Update check** against the latest GitHub release (a notice only, nothing is installed automatically; can be switched off)
- Dialogs in English or Polish (follows the Windows display language)
- Your own players through `config.json`, no code changes

## Supported players

| Player | How it is read | Position / seeking | Status |
|---|---|---|---|
| **Winamp** 2.x / 5.x | Winamp message API | exact position, exact seeking | tested with 2.9x |
| **WACUP** | the same message API as Winamp | exact position, exact seeking | same code as Winamp, feedback welcome |
| **Windows Media Player** (legacy) | UI Automation + open files | real position, approximate seeking (click on the bar) | new in 2.0, being verified |
| **foobar2000**, **MusicBee**, **XMPlay** | window title + open files, play / pause from Windows' audio session, buttons through the command line / media commands | estimated position, **no seeking** | experimental: title formats differ between versions |
| your own player | the same generic mode, defined in `config.json` | as above | see *Configuration* |

Some versions (or plugins) of foobar2000, MusicBee and AIMP can publish SMTC themselves; the generic mode is for the ones that cannot. The generic mode cannot ask the player what it is doing, so it works from the window title; if your player's title looks different from the preset, run `wmp-smtc-bridge.exe --status` (it lists the window titles it sees) and adjust `title_regex`.

## Install

1. Download `wmp-smtc-bridge.exe` from the [latest release](https://github.com/dsg-arch-pl/wmp-smtc-bridge/releases) (and, if you like, check it against `SHA256SUMS.txt`).
2. Put it where it can stay (for example `%LOCALAPPDATA%\Programs\wmp-smtc-bridge\`) and **double-click it**. It adds itself to autostart, to *Settings → Apps* and creates the Start menu source shortcuts. Nothing else to install.
3. Start your player and play something. Open the media flyout (click the volume / network icons, or press a media key).

Double-click the exe again to **uninstall** or **repair** (for example after moving the file).

**Upgrading from the Python version (1.x).** Close nothing by hand: double-click the new exe (in any folder) and choose *No* (repair). The new program stops the old watcher and bridges (it ends processes with the same file name), takes over the autostart entry, the Apps entry and the shortcuts, and reads your existing `config.json`. Then you can delete the old exe.

**Updates.** About a minute after start and then once a day the program asks GitHub for the latest release (a plain request to `api.github.com`, nothing about you or your computer is sent) and shows a notice when a newer version exists. It never downloads or installs anything by itself: *Yes* opens the release page. Check by hand with `--check-update`, switch it off with `"check_updates": false` in `config.json`. Pre-releases (such as betas) are not announced.

**Windows SmartScreen / antivirus.** The exe is not code-signed, so SmartScreen may warn on the first run (*More info → Run anyway*). The source is in this repository and the release exe is built by GitHub Actions from it; compare the SHA-256 in `SHA256SUMS.txt`.

### Command line

| Argument | What it does |
|---|---|
| *(none)* | Install, or uninstall / repair when already installed |
| `--install` | Add to autostart and *Settings → Apps*, start the watcher now |
| `--uninstall` | Remove autostart, the Apps entry and the shortcuts, stop the processes (no questions) |
| `--uninstall --confirm` | The same with confirmation dialogs (this is what *Settings → Apps* runs) |
| `--watch` | Run the watcher (used by autostart) |
| `--bridge <id>` | Run the bridge of one player: `wmp`, `winamp`, `wacup`, `foobar2000`, `musicbee`, `xmplay`, … (started by the watcher) |
| `--launch <id> [path]` | Open the player (target of the Start menu shortcuts) |
| `--check-update` | Look for a newer release now and show the result |
| `--status` | Write `status.txt` (players, shortcuts, window titles, open audio files, recent log lines) and open it; attach it to bug reports |
| `--open-config` | Create `config.json` from a template if missing and open it in Notepad |
| `--dump-ui` | Save WMP's UI tree to `uia_dump.txt` (see *Other WMP languages and views*) |
| `--self-test` | Check the build |
| `--version`, `--help` | Print the version / the list |

The exe has no console window; `--version`, `--help` and `--self-test` print into the console they were started from. Logs and settings live in `%LOCALAPPDATA%\wmp-smtc-bridge\` (`bridge.log` for WMP, `bridge-<player>.log` for the others, `watcher.log`, `update.log`, `config.json`).

## How it works

[![How it works](docs/diagram.png)](docs/diagram.png)

1. The **watcher** waits for the supported players and starts / stops one **bridge process per player** (no window). Separate processes are needed because the media source name belongs to the process.
2. **Windows Media Player:** a background thread reads WMP's window through **UI Automation** (seek slider, transport buttons, now-playing text). WMP does not say which file is playing, so the audio files `wmplayer.exe` holds open are only *candidates*; the text WMP shows decides. In the *Now Playing* view, which has no such text box, a short, bounded scan of the window's texts is used instead.
3. **Winamp / WACUP:** the bridge talks to the player window with Winamp's documented message API (`wa_ipc.h`): state, exact position and length, the current playlist entry (read from the player's memory with `ReadProcessMemory`) and `IPC_JUMPTOTIME` for exact seeking. No UI Automation, no mouse clicks.
4. **Other players:** the bridge reads the main window title with a regular expression, finds the audio file among the files the process has open (the same selector as for WMP) and estimates the position. Buttons go through the player's command line or `WM_APPCOMMAND`.
5. Tags, length and cover art come from Windows itself (music properties and thumbnails of the file).
6. The data is published through a `MediaPlayer`'s SMTC session under its own AppUserModelID. The name Windows 11 shows is taken from a **Start menu shortcut** carrying that ID (the registry `DisplayName` is also set for apps that read it).
7. Play / pause is read from the player's controls and, when they cannot be read, from the **audio session** Windows keeps for the player (an active session means sound is playing).
8. Commands from SMTC go back to the player: `WM_APPCOMMAND` (WMP, generic) or `WM_COMMAND` / IPC (Winamp). When the length of the track is unknown, no progress bar is published rather than a misleading one.

## Configuration

`--open-config` creates and opens `config.json`. All keys are optional:

```json
{
  "language": "auto",
  "check_updates": true,
  "update_interval_hours": 24,
  "players": ["wmp", "winamp", "wacup", "foobar2000", "musicbee", "xmplay"],
  "source_names": { "winamp": "Winamp" },
  "start_menu_shortcuts": true,
  "no_track_title": "No track",
  "custom_players": {}
}
```

| Key | Meaning |
|---|---|
| `language` | Dialog language: `auto` (Windows display language), `en` or `pl` |
| `check_updates`, `update_interval_hours` | Update check on / off and how often (hours) |
| `players` | Which players the watcher follows |
| `source_names` | Name shown as the media source for each player |
| `start_menu_shortcuts` | `false` = do not create the Start menu shortcuts (the Windows 11 flyout may then show *Unknown app*) |
| `no_track_title` | Title shown while no track is identified |
| `custom_players` | Your own players or changes to the presets (below) |
| `seek_names`, `pos_names`, `pause_names`, `play_names` | UI element names of other WMP languages (see below) |

### Adding a player or fixing a preset

`custom_players` adds a player that works like foobar2000 and the other generic ones, or overrides single keys of a preset (the rest is kept):

```json
"custom_players": {
  "aimp": {
    "exe": "AIMP.exe",
    "name": "AIMP",
    "title_regex": "^(?P<text>.+?)(?: - AIMP)?$",
    "paused_regex": "(?i)\\bpaused\\b"
  },
  "foobar2000": { "paused_regex": "\\[paused\\]" }
}
```

`title_regex` is matched against the window title and needs a group called `text` (what is playing; or groups `artist` and `title`); a title that does not match means *stopped*. `paused_regex` is searched in the title; without it a shown title counts as *playing*. Optional: `window_class`, `cli` (command line argument per button, e.g. `{"next": "/next"}`). The syntax is the one of the Python version (`(?P<name>…)`, a leading `(?i)`), translated internally.

## Other WMP languages and views

The UI element names are **language-dependent**. The defaults are Polish (`Szukaj`, `Pozycja bieżąca`, `Wstrzymaj`, `Odtwórz`) plus guessed English names (`Seek`, `Current position`, `Pause`, `Play`) that are **not verified**. To adapt the bridge:

1. Start WMP and play something.
2. Run `wmp-smtc-bridge.exe --dump-ui`. It writes `uia_dump.txt` to the data folder and opens it.
3. Find the `Slider` for seeking, the `Edit` with the current time and the buttons inside the group named `TransportButtongroup`.
4. Put those names into `config.json` as `seek_names`, `pos_names`, `pause_names` (the button shown while playing) and `play_names` (shown while paused).

The same dump is the best bug report if the bridge does not react in some WMP view or skin: start WMP in that view, run `--dump-ui` and attach `uia_dump.txt` to an issue.

## Troubleshooting

- **"Unknown app" in the Windows 11 media flyout:** the name comes from the Start menu shortcut in the folder *WMP-SMTC Bridge*. Check that it exists (double-click the exe → *repair* recreates it), then close and reopen the player. Windows may need a minute, or a sign-out, to pick up a new shortcut.
- **A player is not followed:** run `--status`. It shows whether the player is seen as running, which audio files it holds open and the recent log lines.
- **WMP: no progress, wrong play state or wrong track:** look at the lines `WMP UI: …` in `bridge.log` (they say which controls were found and why one was lost). WMP hides or rebuilds its bottom bar (seek slider and buttons) in some views and when the window is minimized; then seeking is unavailable until the bar is back, but the play / pause state keeps working because it is also read from Windows' audio session. If a control stays *NO* while it is visible, your WMP uses other UI names: see *Other WMP languages and views*.
- **foobar2000 / MusicBee / XMPlay / custom player shows no track, no cover or the wrong state:** run `--status` and look at the *window title seen* and *open audio files* lines. Adjust `title_regex` / `paused_regex` (see above). Play / pause is taken from Windows' audio session of the player (and from the title if the pattern knows `paused`). Without an identified file there is no cover art and no progress bar.
- **The exe does nothing visible:** that is normal, it runs in the background. Check `status.txt` (`--status`) and the logs.

## Known issues

- **2.0.0-beta.1:** Winamp and WACUP are the tested paths. Windows Media Player and the generic players are written from the players' behaviour and documentation and are being verified on real installations; please report what you see together with `--status`.
- **foobar2000, MusicBee, XMPlay** are supported through the generic mode: estimated position, no seeking, and cover art only when the playing file can be identified. Old versions (for example foobar2000 0.8) show a plain title, newer ones may publish SMTC themselves.
- **Media source name:** other apps show the source differently: some read the raw ID (`WindowsMediaPlayer`, `Winamp`), others a shortened name. The Windows 11 flyout uses the shortcut name; if it still says *Unknown app* please open an issue with your Windows build number.
- **Winamp** is supported through its message API only; there are no thumbnail-toolbar buttons and no Winamp plugin.

## Limitations

- Local audio files only (no CDs or video). Winamp streams show the title Winamp displays, without cover art.
- Track identification in WMP relies on its now-playing text; tracks with duplicate titles may be ambiguous.
- Seeking in WMP is approximate (about a second) because it is a click on a 700–800 px bar.
- WMP support depends on its UI Automation tree; a different WMP build or skin may change it.

## Similar projects

This is not the only way to get an old player into the Windows media controls. Depending on what you use, one of these may suit you better:

| Project | What it does |
|---|---|
| [T0biasCZe/Windows-Media-Player-Discord-RPC](https://github.com/T0biasCZe/Windows-Media-Player-Discord-RPC) | Discord Rich Presence for Windows Media Player; recent versions also pass the data and controls to SMTC |
| [laszlolukacs/gen_smtcinterop](https://www.github.com/laszlolukacs/gen_smtcinterop) | Winamp plugin (DLL, Winamp 5.9.1) that exposes SMTC; installed inside Winamp |
| plugins for AIMP, foobar2000 (`foo_mediacontrol`) and MusicBee (`mb_MediaControl`) | SMTC support for those players, listed in the [Music Presence docs](https://docs.musicpresence.app/setup/media-player/) |
| [jayfunc/WindowsMediaController](https://github.com/jayfunc/WindowsMediaController) | library for reading and controlling SMTC sessions (handy for testing) |

What this project does differently: it works **from outside** (no plugin to install in the player), covers several players with one small background program and gives each its own source name in Windows 11. Do you know another similar project? Tell me in [Issues](https://github.com/dsg-arch-pl/wmp-smtc-bridge/issues) and I will add it.

## Build from source

You need Visual Studio 2022 (workload *Desktop development with C++*) and CMake (included in that workload).

```bat
native\build.bat
```

or open the `native` folder in Visual Studio (*File → Open → Folder*) and build the **Release** configuration (choose `x64-Release` in the list at the top: the default is Debug, which gives a much larger exe). The result is `native\build\Release\wmp-smtc-bridge.exe` (a static C runtime: nothing else to copy). A development build carries the suffix `-native` on its data folder, mutexes and shortcuts so it can sit next to an installed release; `-DWMPB_FINAL=ON` drops it (the release workflow does that).

`ctest --test-dir native\build -C Release` runs the unit tests of the platform-independent core; they also build and run on Linux (`cmake -S native -B build && cmake --build build && ctest --test-dir build`). `python tools/measure.py` opens a small window with the exe size and the memory of the running processes. More in [`native/README.md`](native/README.md) and [`RELEASING.md`](RELEASING.md).

```
native/          the program (C++20, C++/WinRT, Windows API)
legacy-python/   the Python version 1.x (kept for reference and for the 1.x line)
docs/            pictures; tools/ regenerates them (make_icon, make_overview, make_diagram)
assets/          the icon
```

## Contributing

Bug reports and pull requests are welcome in [Issues](https://github.com/dsg-arch-pl/wmp-smtc-bridge/issues). Verified UI names for other WMP languages and working title patterns for other players are especially useful.

## Credits

Created by [@dsg-arch-pl](https://github.com/dsg-arch-pl), built together with [Claude](https://claude.ai) by Anthropic.

## License

[MIT](LICENSE)
