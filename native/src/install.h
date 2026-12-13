// Install / uninstall: autostart shortcut, Settings > Apps entry, source shortcuts, processes.
#pragma once
#include <string>

namespace wmpb {

bool IsInstalled();
std::wstring StartupShortcutPath();

// Creates the autostart shortcut, the Apps entry and the Start menu source shortcuts of the
// installed players. Needs an STA thread. Returns the names of the source shortcuts created.
std::wstring Install();

struct UninstallResult {
    bool autostartRemoved = false;
    int shortcuts = 0;
    int killed = 0;
};
UninstallResult Uninstall();

int StopRunning();                 // ends other processes of this exe (watcher, bridges)
bool StartWatcherDetached();
void DeleteExeAndDataLater();      // hidden PowerShell: waits for this process, then deletes

bool RegisterUninstallEntry();
bool RemoveUninstallEntry();

}  // namespace wmpb
