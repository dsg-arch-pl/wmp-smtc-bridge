# Releasing

1. Bump `__version__` in `wmp_common.py` and add a section to `CHANGELOG.md`.
2. Build and test locally on Windows:
   ```bat
   build.bat
   dist\wmp-smtc-bridge.exe --self-test
   ```
   Then double-click `dist\wmp-smtc-bridge.exe` and check: installs, the WMP track (library view AND Now Playing view) and the Winamp track appear in the Windows media flyout under their own names, seeking works, uninstall removes the shortcuts in the Start menu folder *WMP-SMTC Bridge*.
3. Commit and push to `main`.
4. Run the unit tests locally (`python -m pytest -q tests`; CI repeats them). Tag and push the tag. This triggers *Build Windows exe*, which builds, self-tests and attaches `wmp-smtc-bridge.exe` and `SHA256SUMS.txt` to the GitHub release (it creates the release if it does not exist):
   ```bat
   git tag v1.3.0
   git push origin v1.3.0
   ```
5. Open the release on GitHub, paste the changelog section as the description, publish.

Publish the release itself (not a draft, not marked *pre-release*): the in-program update check reads GitHub's *latest release*, so a draft or pre-release is never offered to users.

Dry run without a tag: *Actions → Build Windows exe → Run workflow*. The exe is then available as a workflow artifact.

If antivirus false positives are a problem, try the folder build: `python build_exe.py --onedir` and zip `dist\wmp-smtc-bridge\`.
