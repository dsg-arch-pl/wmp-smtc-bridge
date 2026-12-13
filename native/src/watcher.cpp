#include "watcher.h"

#include "common.h"

#include <tlhelp32.h>

#include <chrono>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "players.h"

namespace wmpb {

namespace {

std::set<std::wstring> RunningProcesses() {
    std::set<std::wstring> names;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return names;
    PROCESSENTRY32W e{};
    e.dwSize = sizeof(e);
    for (BOOL ok = Process32FirstW(snap, &e); ok; ok = Process32NextW(snap, &e)) names.insert(ToLower(e.szExeFile));
    CloseHandle(snap);
    return names;
}

HANDLE StartBridge(const Player& p) {
    std::wstring exe = ExePath();
    std::wstring cmd = L"\"" + exe + L"\" --bridge " + Utf8ToWide(p.id);
    std::vector<wchar_t> buf(cmd.begin(), cmd.end());
    buf.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::wstring dir = FolderOf(exe);
    if (!CreateProcessW(exe.c_str(), buf.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, dir.c_str(), &si, &pi))
        return nullptr;
    CloseHandle(pi.hThread);
    return pi.hProcess;
}

// A short-lived separate process, so the watcher itself stays as small as it is.
HANDLE StartUpdateCheck() {
    std::wstring exe = ExePath();
    std::wstring cmd = L"\"" + exe + L"\" --check-update --auto";
    std::vector<wchar_t> buf(cmd.begin(), cmd.end());
    buf.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    std::wstring dir = FolderOf(exe);
    if (!CreateProcessW(exe.c_str(), buf.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, dir.c_str(), &si, &pi))
        return nullptr;
    CloseHandle(pi.hThread);
    return pi.hProcess;
}

HANDLE g_mutex = nullptr;

}  // namespace

int RunWatcher() {
    OpenLog(L"watcher.log");
    g_mutex = CreateMutexW(nullptr, FALSE, (std::wstring(L"Local\\WMPSmtcWatcherMutex") + kSuffix).c_str());
    if (!g_mutex || GetLastError() == ERROR_ALREADY_EXISTS) {
        Log(L"The watcher is already running.");
        return 0;
    }
    std::vector<std::string> ids = EnabledPlayers();
    std::vector<HANDLE> procs(ids.size(), nullptr);
    std::wstring list;
    for (const auto& id : ids) list += (list.empty() ? L"" : L", ") + FindPlayer(id)->name;
    Logf(L"Watcher %s running. Waiting for: %s", kVersion, list.c_str());

    // first update check shortly after the start, then every update_interval_hours
    auto nextUpdate = std::chrono::steady_clock::now() + std::chrono::seconds(60);
    HANDLE updater = nullptr;

    for (;;) {
        std::set<std::wstring> running = RunningProcesses();
        for (size_t i = 0; i < ids.size(); ++i) {
            const Player& p = *FindPlayer(ids[i]);
            bool up = false;
            for (const auto& exe : p.exes) up = up || running.count(exe) > 0;
            bool alive = procs[i] && WaitForSingleObject(procs[i], 0) == WAIT_TIMEOUT;
            if (procs[i] && !alive) {  // the bridge ended by itself
                CloseHandle(procs[i]);
                procs[i] = nullptr;
            }
            if (up && !procs[i]) {
                procs[i] = StartBridge(p);
                Logf(L"%s started -> starting its bridge", p.name.c_str());
            } else if (!up && procs[i]) {
                TerminateProcess(procs[i], 0);
                CloseHandle(procs[i]);
                procs[i] = nullptr;
                Logf(L"%s closed -> bridge stopped", p.name.c_str());
            }
        }
        if (updater && WaitForSingleObject(updater, 0) != WAIT_TIMEOUT) {
            CloseHandle(updater);
            updater = nullptr;
        }
        if (std::chrono::steady_clock::now() >= nextUpdate) {
            double hours = Config().NumberOr("update_interval_hours", 24);
            if (hours < 1) hours = 1;
            nextUpdate = std::chrono::steady_clock::now() + std::chrono::seconds(static_cast<long long>(hours * 3600));
            if (CfgBool("check_updates", true) && !updater) updater = StartUpdateCheck();
        }
        std::this_thread::sleep_for(std::chrono::seconds(2));
    }
}

}  // namespace wmpb
