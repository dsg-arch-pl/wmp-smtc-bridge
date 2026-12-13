// Shortcuts. The Windows 11 media flyout does not read the registry name of an AppUserModelID;
// it looks for a Start menu shortcut carrying the same ID (System.AppUserModel.ID) and shows that
// shortcut's name and icon. So every player gets
//     Start menu\Programs\WMP-SMTC Bridge\<source name>.lnk
// whose target just opens the real player (so an extra Start menu entry is harmless).
// All functions create COM objects and must run on an STA thread (see RunInSta).
#pragma once
#include <string>

#include "players.h"

namespace wmpb {

// Generic shortcut; appId may be nullptr.
bool CreateLink(const std::wstring& lnkPath, const std::wstring& target, const std::wstring& args,
                const std::wstring& workDir, const std::wstring& iconPath, const std::wstring& description,
                const wchar_t* appId);

std::wstring SourceShortcutFolder();
std::wstring SourceShortcutPath(const Player& p);
bool CreateSourceShortcut(const Player& p, const std::wstring& playerExe);
bool EnsureSourceShortcut(const Player& p, const std::wstring& playerExe);  // only when missing
int RemoveSourceShortcuts();                                                // returns how many

}  // namespace wmpb
