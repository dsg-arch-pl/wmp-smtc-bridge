# Releasing

The native program (`native/`) is released with tags `v2.*`. Tags `v1.*` belong to the Python line in `legacy-python/`.

1. Set the version in `native/src/common.h` (`kVersion`) and `native/src/app.rc.in` (the four `2,0,0,N` / `"2.0.0..."` places), and add a section to `CHANGELOG.md`.
2. Build and test locally on Windows (Visual Studio 2022, workload *Desktop development with C++*):
   ```bat
   native\build.bat
   native\build\Release\wmp-smtc-bridge.exe --self-test
   ```
   A local build carries the `-native` suffix (its own data folder, mutexes and shortcuts), so it can sit next to an installed release. Walk through the checks in `native/README.md`: Winamp / WACUP, WMP in both views, a generic player, install, repair, uninstall from *Settings > Apps*.
3. Commit and push to `main`. *Build native (C++)* runs the unit tests (Linux) and builds and self-tests the exe (Windows); the exe is an artifact of the run.
4. Tag and push the tag. This builds the release exe with `-DWMPB_FINAL=ON` (no suffix), self-tests it and attaches `wmp-smtc-bridge.exe` and `SHA256SUMS.txt` to the GitHub release (the release is created if it does not exist; a tag containing a dash, such as `v2.0.0-beta.1`, is marked pre-release):
   ```bat
   git tag v2.0.0
   git push origin v2.0.0
   ```
5. Open the release on GitHub, paste the changelog section as the description, publish.

The in-program update check reads GitHub's *latest release*: a draft or a pre-release is never offered to users. So publish betas as pre-releases and the final version as a normal release.

Dry run without a tag: *Actions → Build native (C++) → Run workflow*. The exe is then available as a workflow artifact.

The Python line: `legacy-python/` (see `legacy-python/build_exe.py`), tags `v1.*`, workflow *Build Python exe (legacy 1.x)*.

Pictures: `python tools/make_icon.py`, `python tools/make_overview.py`, `python tools/make_diagram.py` + `python tools/render_diagram.py` (need `playwright` and `pillow`).
