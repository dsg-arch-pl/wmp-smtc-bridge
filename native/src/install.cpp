#include "install.h"

#include "common.h"

#include <shlobj.h>
#include <tlhelp32.h>

#include <vector>

#include "players.h"
#include "shortcuts.h"

namespace wmpb {

namespace {

std::wstring UninstallKey() { return L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\WMP-SMTC-Bridge" + std::wstring(kSuffix); }

std::wstring StartupFolder() {
    PWSTR p = nullptr;
    std::wstring out;
    if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_Startup, 0, nullptr, &p)) && p) {
        out = p;
        CoTaskMemFree(p);
    }
    return out;
}

bool SetString(HKEY k, const wchar_t* name, const std::wstring& v) {
    return RegSetValueExW(k, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(v.c_str()),
                          static_cast<DWORD>((v.size() + 1) * sizeof(wchar_t))) == ERROR_SUCCESS;
}

bool SetDword(HKEY k, const wchar_t* name, DWORD v) {
    return RegSetValueExW(k, name, 0, REG_DWORD, reinterpret_cast<const BYTE*>(&v), sizeof(v)) == ERROR_SUCCESS;
}

std::wstring Base64Utf16(const std::wstring& text) {
    static const char kAlphabet[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    const unsigned char* d = reinterpret_cast<const unsigned char*>(text.data());
    size_t n = text.size() * sizeof(wchar_t);
    std::wstring out;
    for (size_t i = 0; i < n; i += 3) {
        unsigned v = d[i] << 16;
        if (i + 1 < n) v |= d[i + 1] << 8;
        if (i + 2 < n) v |= d[i + 2];
        out += static_cast<wchar_t>(kAlphabet[(v >> 18) & 63]);
        out += static_cast<wchar_t>(kAlphabet[(v >> 12) & 63]);
        out += i + 1 < n ? static_cast<wchar_t>(kAlphabet[(v >> 6) & 63]) : L'=';
        out += i + 2 < n ? static_cast<wchar_t>(kAlphabet[v & 63]) : L'=';
    }
    return out;
}

}  // namespace

std::wstring StartupShortcutPath() {
    std::wstring name = L"WMP-SMTC Bridge";
    if (*kSuffix) name += L" (native)";
    return StartupFolder() + L"\\" + name + L".lnk";
}

bool IsInstalled() { return GetFileAttributesW(StartupShortcutPath().c_str()) != INVALID_FILE_ATTRIBUTES; }

bool RegisterUninstallEntry() {
    std::wstring exe = ExePath();
    HKEY k = nullptr;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, UninstallKey().c_str(), 0, nullptr, 0, KEY_SET_VALUE, nullptr, &k, nullptr) !=
        ERROR_SUCCESS)
        return false;
    SYSTEMTIME st;
    GetLocalTime(&st);
    wchar_t date[16];
    swprintf(date, 16, L"%04d%02d%02d", st.wYear, st.wMonth, st.wDay);
    WIN32_FILE_ATTRIBUTE_DATA info{};
    GetFileAttributesExW(exe.c_str(), GetFileExInfoStandard, &info);

    SetString(k, L"DisplayName", std::wstring(kAppName) + (*kSuffix ? L" (native)" : L""));
    SetString(k, L"DisplayVersion", kVersion);
    SetString(k, L"Publisher", L"dsg-arch-pl");
    SetString(k, L"DisplayIcon", L"\"" + exe + L"\"");
    SetString(k, L"InstallLocation", FolderOf(exe));
    SetString(k, L"InstallDate", date);
    SetString(k, L"UninstallString", L"\"" + exe + L"\" --uninstall --confirm");
    SetString(k, L"URLInfoAbout", std::wstring(L"https://github.com/") + kRepo);
    SetString(k, L"HelpLink", std::wstring(L"https://github.com/") + kRepo + L"/issues");
    SetDword(k, L"NoModify", 1);
    SetDword(k, L"NoRepair", 1);
    SetDword(k, L"EstimatedSize", info.nFileSizeLow / 1024);
    RegCloseKey(k);
    return true;
}

bool RemoveUninstallEntry() { return RegDeleteTreeW(HKEY_CURRENT_USER, UninstallKey().c_str()) == ERROR_SUCCESS; }

std::wstring Install() {
    std::wstring exe = ExePath();
    CreateLink(StartupShortcutPath(), exe, L"--watch", FolderOf(exe), exe, std::wstring(kAppName), nullptr);
    RegisterUninstallEntry();

    std::wstring names;
    for (const Player& p : Players()) {
        if (!p.implemented) continue;
        std::wstring playerExe = FindPlayerExe(p);
        if (playerExe.empty()) continue;  // the bridge adds the shortcut when the player first runs
        if (CreateSourceShortcut(p, playerExe)) names += (names.empty() ? L"" : L", ") + SourceName(p);
    }
    return names.empty() ? std::wstring(L"-") : names;
}

int StopRunning() {
    std::wstring self = ExePath();
    std::wstring selfName = ToLower(FileName(self));
    DWORD myPid = GetCurrentProcessId();
    int killed = 0;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;
    PROCESSENTRY32W e{};
    e.dwSize = sizeof(e);
    std::vector<DWORD> pids;
    for (BOOL ok = Process32FirstW(snap, &e); ok; ok = Process32NextW(snap, &e)) {
        if (e.th32ProcessID != myPid && ToLower(e.szExeFile) == selfName) pids.push_back(e.th32ProcessID);
    }
    CloseHandle(snap);
    for (DWORD pid : pids) {
        HANDLE h = OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid);
        if (!h) continue;
        wchar_t path[1024];
        DWORD size = 1024;
        // same file NAME, any folder: this also ends an older copy (e.g. the Python 1.x exe) that is being replaced
        if (QueryFullProcessImageNameW(h, 0, path, &size) && ToLower(FileName(path)) == selfName) {
            if (TerminateProcess(h, 0)) {
                WaitForSingleObject(h, 3000);
                ++killed;
            }
        }
        CloseHandle(h);
    }
    return killed;
}

UninstallResult Uninstall() {
    UninstallResult r;
    RemoveUninstallEntry();
    for (const Player& p : Players()) UnregisterAppId(p.appId);
    r.shortcuts = RemoveSourceShortcuts();
    r.autostartRemoved = DeleteFileW(StartupShortcutPath().c_str()) != 0;
    r.killed = StopRunning();
    return r;
}

bool StartWatcherDetached() {
    std::wstring exe = ExePath();
    std::wstring cmd = L"\"" + exe + L"\" --watch";
    std::vector<wchar_t> buf(cmd.begin(), cmd.end());
    buf.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::wstring dir = FolderOf(exe);
    if (!CreateProcessW(exe.c_str(), buf.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                        nullptr, dir.c_str(), &si, &pi))
        return false;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
}

// A running exe cannot delete itself: a hidden PowerShell waits for this process to end,
// then removes the file and the data folder. No console window, no polling with ping.
void DeleteExeAndDataLater() {
    const std::wstring script =
        L"$ErrorActionPreference='SilentlyContinue';"
        L"Wait-Process -Id ([int]$env:WMPB_PID) -Timeout 60;"
        L"for ($i=0; $i -lt 40; $i++) {"
        L"  Remove-Item -LiteralPath $env:WMPB_EXE -Force;"
        L"  if (-not (Test-Path -LiteralPath $env:WMPB_EXE)) { break };"
        L"  Start-Sleep -Milliseconds 500 };"
        L"Remove-Item -LiteralPath $env:WMPB_DIR -Recurse -Force";
    SetEnvironmentVariableW(L"WMPB_EXE", ExePath().c_str());
    SetEnvironmentVariableW(L"WMPB_DIR", DataDir().c_str());
    SetEnvironmentVariableW(L"WMPB_PID", std::to_wstring(GetCurrentProcessId()).c_str());
    std::wstring cmd = L"powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass "
                       L"-EncodedCommand " + Base64Utf16(script);
    std::vector<wchar_t> buf(cmd.begin(), cmd.end());
    buf.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    if (CreateProcessW(nullptr, buf.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, nullptr,
                       nullptr, &si, &pi)) {
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
    }
}

}  // namespace wmpb
