// Windows-specific shared pieces: version, paths, config, language, logging, dialogs.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <initializer_list>
#include <string>
#include <utility>

#include "util.h"

// While the native version is developed next to the Python one, everything it creates
// (data folder, mutexes, Apps entry, autostart entry) carries this suffix, so both can be
// installed without touching each other. CMake option WMPB_FINAL=ON (defines WMPB_FINAL)
// drops the suffix for the real release.
#ifdef WMPB_FINAL
#define WMPB_SUFFIX L""
#else
#define WMPB_SUFFIX L"-native"
#endif

namespace wmpb {

inline constexpr const wchar_t* kVersion = L"2.0.0-beta.1";
inline constexpr const wchar_t* kAppName = L"WMP-SMTC Bridge";
inline constexpr const wchar_t* kRepo = L"dsg-arch-pl/wmp-smtc-bridge";
inline constexpr const wchar_t* kSuffix = WMPB_SUFFIX;

std::wstring Utf8ToWide(const std::string& s);
std::string WideToUtf8(const std::wstring& s);

const std::wstring& DataDir();   // %LOCALAPPDATA%\wmp-smtc-bridge<suffix>, created on first use
std::wstring ExePath();          // full path of this executable

// ---- configuration (<DataDir>\config.json, all keys optional)
const Json& Config();
std::wstring CfgString(const char* key, const std::wstring& def);
bool CfgBool(const char* key, bool def);

// ---- language of the dialogs: "pl" or "en" (config "language": "auto" | "pl" | "en")
const std::wstring& UiLanguage();
std::wstring Tr(const char* key, std::initializer_list<std::pair<const wchar_t*, std::wstring>> args = {});

// ---- log file (English on purpose); rotates at 1 MB
void OpenLog(const std::wstring& fileName);
void Log(const std::wstring& line);
void Logf(const wchar_t* format, ...);

// ---- dialogs
int MsgBox(const std::wstring& text, UINT flags = MB_OK | MB_ICONINFORMATION);

// ---- registry: display name of an AppUserModelID (some apps read it)
bool RegisterAppId(const std::wstring& appId, const std::wstring& displayName);
bool UnregisterAppId(const std::wstring& appId);

// Runs fn on a fresh single-threaded-apartment thread (shell COM objects want an STA)
// and waits for it.
void RunInSta(void (*fn)(void*), void* arg);

}  // namespace wmpb
