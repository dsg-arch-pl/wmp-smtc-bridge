// WMP-SMTC Bridge (native): entry point and command line.
#include "common.h"

#include <unknwn.h>

#include <shellapi.h>

#include <string>
#include <vector>

#include <winrt/Windows.Foundation.h>
#include <winrt/base.h>

#include "bridge.h"
#include "audio.h"
#include "install.h"
#include "openfiles.h"
#include "players.h"
#include "shortcuts.h"
#include "status.h"
#include "titles.h"
#include "update.h"
#include "wmp.h"
#include "watcher.h"

using namespace wmpb;

namespace {

const wchar_t kHelp[] =
    L"WMP-SMTC Bridge (native)\n\n"
    L"  (no arguments)         install, or uninstall / repair when already installed\n"
    L"  --watch                run the watcher (autostart)\n"
    L"  --bridge <id>          run the bridge of one player: wmp, winamp, wacup, foobar2000, musicbee, xmplay, ...\n"
    L"  --install              add to autostart and Settings > Apps, start the watcher\n"
    L"  --uninstall            remove autostart, the Apps entry and the shortcuts (no questions)\n"
    L"  --uninstall --confirm  the same with confirmation dialogs (Settings > Apps uses this)\n"
    L"  --launch <id> [path]   open the player (target of the Start menu source shortcuts)\n"
    L"  --check-update [--auto] look for a newer release on GitHub\n"
    L"  --status               write status.txt (players, shortcuts, window titles, logs) and open it\n"
    L"  --open-config          create config.json from a template if missing and open it\n"
    L"  --dump-ui              save the UI tree of the WMP window to uia_dump.txt (other WMP languages / views)\n"
    L"  --self-test            check the build (used by CI)\n"
    L"  --version, --help";

// The exe has no console of its own: print into the console it was started from, if any,
// otherwise show a dialog.
void Print(const std::wstring& text) {
    if (AttachConsole(ATTACH_PARENT_PROCESS)) {
        HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
        std::wstring line = text + L"\r\n";
        DWORD written = 0;
        if (out && out != INVALID_HANDLE_VALUE && WriteConsoleW(out, line.c_str(), static_cast<DWORD>(line.size()), &written, nullptr))
            return;
    }
    MsgBox(text);
}

void DoInstall() {
    std::wstring names = Install();
    StartWatcherDetached();
    MsgBox(Tr("installed", {{L"lnk", StartupShortcutPath()}, {L"data", DataDir()}, {L"names", names}}));
}

void DoUninstall(bool confirm) {
    if (confirm && MsgBox(Tr("confirm_uninstall"), MB_YESNO | MB_ICONQUESTION) != IDYES) return;
    UninstallResult r = Uninstall();
    if (confirm && MsgBox(Tr("delete_files", {{L"data", DataDir()}}), MB_YESNO | MB_ICONQUESTION) == IDYES) {
        MsgBox(Tr("files_deleted"));
        DeleteExeAndDataLater();
        return;
    }
    MsgBox(Tr("uninstalled", {{L"removed", r.autostartRemoved ? Tr("yes") : Tr("not_installed")},
                              {L"shortcuts", std::to_wstring(r.shortcuts)},
                              {L"killed", std::to_wstring(r.killed)},
                              {L"data", DataDir()}}));
}

void DoToggle() {
    if (!IsInstalled()) {
        DoInstall();
        return;
    }
    int answer = MsgBox(Tr("already"), MB_YESNOCANCEL | MB_ICONQUESTION);
    if (answer == IDYES) {
        DoUninstall(false);
    } else if (answer == IDNO) {
        StopRunning();
        DoInstall();
    }
}

void DoLaunch(const std::string& id, const std::wstring& path) {
    const Player* p = FindPlayer(id);
    if (!p) {
        MsgBox(L"Unknown player: " + Utf8ToWide(id), MB_OK | MB_ICONERROR);
        return;
    }
    std::wstring exe = path;
    if (exe.empty() || GetFileAttributesW(exe.c_str()) == INVALID_FILE_ATTRIBUTES) exe = FindPlayerExe(*p);
    if (exe.empty()) {
        MsgBox(Tr("launch_fail", {{L"player", p->name}}), MB_OK | MB_ICONERROR);
        return;
    }
    ShellExecuteW(nullptr, L"open", exe.c_str(), nullptr, FolderOf(exe).c_str(), SW_SHOWNORMAL);
}

int DoSelfTest() {
    std::wstring report = std::wstring(kAppName) + L" " + kVersion + L"\r\n";
    bool failed = false;
    auto check = [&](const wchar_t* name, bool ok) {
        report += (ok ? L"OK    " : L"FAIL  ") + std::wstring(name) + L"\r\n";
        failed = failed || !ok;
    };
    check(L"player table", Players().size() >= 2 && FindPlayer("winamp") && FindPlayer("wacup"));
    bool patterns = true;
    for (const Player& p : Players()) {
        TitlePattern t, pz;
        if (p.driver == "generic") {
            patterns = patterns && t.Compile(p.titleRegex);
            if (!p.pausedRegex.empty()) patterns = patterns && pz.Compile(p.pausedRegex);
        }
    }
    check(L"title patterns of the generic players", patterns);
    check(L"open-files API (handle table)", OpenFilesApiWorks());
    {   // must not fail or crash even when the process has no audio session
        AudioState a = GetAudioState({GetCurrentProcessId()});
        check(L"audio sessions API", a == AudioState::Unknown || a == AudioState::Idle || a == AudioState::Playing);
    }
    check(L"all built-in players have a driver", FindPlayer("wmp") && FindPlayer("foobar2000") && FindPlayer("xmplay"));
    check(L"language detection", UiLanguage() == L"pl" || UiLanguage() == L"en");
    check(L"texts", !Tr("installed").empty() && Tr("installed").find(L"{app}") == std::wstring::npos);
    check(L"data folder", GetFileAttributesW(DataDir().c_str()) != INVALID_FILE_ATTRIBUTES);
    bool wrt = true;
    try {
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        winrt::Windows::Foundation::Uri uri(L"https://example.com/");  // activates a WinRT class
        wrt = uri.Host() == L"example.com";
    } catch (...) {
        wrt = false;
    }
    check(L"Windows Runtime", wrt);
    report += L"INFO  dialog language: " + UiLanguage() + L"\r\n";

    HANDLE f = CreateFileW((DataDir() + L"\\self-test.txt").c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (f != INVALID_HANDLE_VALUE) {
        std::string utf8 = WideToUtf8(report);
        DWORD w = 0;
        WriteFile(f, utf8.data(), static_cast<DWORD>(utf8.size()), &w, nullptr);
        CloseHandle(f);
    }
    if (AttachConsole(ATTACH_PARENT_PROCESS)) {
        HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
        DWORD w = 0;
        if (out && out != INVALID_HANDLE_VALUE) WriteConsoleW(out, report.c_str(), static_cast<DWORD>(report.size()), &w, nullptr);
    }
    return failed ? 1 : 0;
}

int Run(const std::vector<std::wstring>& args) {
    const std::wstring mode = args.empty() ? L"" : ToLower(args[0]);
    auto arg = [&](size_t i) { return i < args.size() ? args[i] : std::wstring(); };
    auto hasFlag = [&](const wchar_t* flag) {
        for (size_t i = 1; i < args.size(); ++i)
            if (ToLower(args[i]) == flag) return true;
        return false;
    };

    if (mode == L"--version") {
        Print(std::wstring(kAppName) + L" " + kVersion);
        return 0;
    }
    if (mode == L"--help" || mode == L"-h" || mode == L"/?") {
        Print(kHelp);
        return 0;
    }
    if (mode == L"--self-test") return DoSelfTest();
    if (mode == L"--watch") return RunWatcher();
    if (mode == L"--bridge") return RunBridge(WideToUtf8(ToLower(arg(1))));
    if (mode == L"--check-update") return CheckForUpdates(hasFlag(L"--auto"));

    // the remaining modes talk to the shell (shortcuts): they want a single-threaded apartment
    winrt::init_apartment(winrt::apartment_type::single_threaded);
    if (mode == L"--install") DoInstall();
    else if (mode == L"--uninstall") DoUninstall(hasFlag(L"--confirm"));
    else if (mode == L"--launch") DoLaunch(WideToUtf8(ToLower(arg(1))), arg(2));
    else if (mode == L"--status") ShowStatus();
    else if (mode == L"--dump-ui") {
        std::wstring path = DataDir() + L"\\uia_dump.txt";
        if (DumpWmpUi(path)) {
            MsgBox(Tr("dump_ok", {{L"path", path}}));
            ShellExecuteW(nullptr, L"open", L"notepad.exe", (L"\"" + path + L"\"").c_str(), nullptr, SW_SHOWNORMAL);
        } else {
            MsgBox(Tr("dump_fail"), MB_OK | MB_ICONWARNING);
        }
    }
    else if (mode == L"--open-config") OpenConfig();
    else if (mode.empty()) DoToggle();
    else Print(kHelp);
    return 0;
}

}  // namespace

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
    int argc = 0;
    LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    std::vector<std::wstring> args;
    for (int i = 1; i < argc; ++i) args.emplace_back(argv[i]);
    if (argv) LocalFree(argv);

    try {
        return Run(args);
    } catch (winrt::hresult_error const& e) {
        std::wstring msg = e.message().c_str();
        OpenLog(L"error.log");
        Log(msg);
        MsgBox(Tr("failed", {{L"err", msg}, {L"log", DataDir() + L"\\error.log"}}), MB_OK | MB_ICONERROR);
    } catch (std::exception const& e) {
        std::wstring msg = Utf8ToWide(e.what());
        OpenLog(L"error.log");
        Log(msg);
        MsgBox(Tr("failed", {{L"err", msg}, {L"log", DataDir() + L"\\error.log"}}), MB_OK | MB_ICONERROR);
    }
    return 1;
}
