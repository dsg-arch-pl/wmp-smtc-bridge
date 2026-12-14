#include "status.h"

#include "common.h"

#include <shellapi.h>

#include <string>
#include <vector>
#include "audio.h"
#include "generic.h"
#include "install.h"
#include "openfiles.h"
#include "players.h"
#include "shortcuts.h"

namespace wmpb {

namespace {

std::string ReadAll(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return std::string();
    std::string data;
    char buf[4096];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) data.append(buf, got);
    CloseHandle(h);
    return data;
}

void WriteAllBom(const std::wstring& path, const std::string& utf8) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    const char bom[] = "\xEF\xBB\xBF";
    DWORD w = 0;
    WriteFile(h, bom, 3, &w, nullptr);
    WriteFile(h, utf8.data(), static_cast<DWORD>(utf8.size()), &w, nullptr);
    CloseHandle(h);
}

std::wstring Tail(const std::wstring& file, int lines) {
    std::string data = ReadAll(DataDir() + L"\\" + file);
    if (data.empty()) return L"(no log yet)\n";
    std::vector<std::string> all;
    size_t start = 0;
    while (start < data.size()) {
        size_t end = data.find('\n', start);
        if (end == std::string::npos) end = data.size();
        std::string line = data.substr(start, end - start);
        if (!line.empty() && line.back() == '\r') line.pop_back();
        all.push_back(line);
        start = end + 1;
    }
    std::wstring out;
    for (size_t i = all.size() > static_cast<size_t>(lines) ? all.size() - lines : 0; i < all.size(); ++i)
        out += Utf8ToWide(all[i]) + L"\n";
    return out;
}

void OpenInNotepad(const std::wstring& path) {
    ShellExecuteW(nullptr, L"open", L"notepad.exe", (L"\"" + path + L"\"").c_str(), nullptr, SW_SHOWNORMAL);
}

}  // namespace

void ShowStatus() {
    std::wstring out;
    out += std::wstring(kAppName) + L" " + kVersion + L" (native)\n";
    out += L"Data folder: " + DataDir() + L"\n";
    out += L"Dialog language: " + UiLanguage() + L"\n";
    out += std::wstring(L"Config: ") +
           (GetFileAttributesW((DataDir() + L"\\config.json").c_str()) != INVALID_FILE_ATTRIBUTES
                ? L"config.json present" : L"defaults (no config.json)") + L"\n";
    out += std::wstring(L"Open-files API: ") + (OpenFilesApiWorks() ? L"works" : L"NOT working") + L"\n";
    out += std::wstring(L"Autostart entry: ") + (IsInstalled() ? L"yes" : L"NO") + L"\n";
    out += std::wstring(L"Update check: ") + (CfgBool("check_updates", true) ? L"on" : L"off") + L"\n";
    std::string upd = ReadAll(DataDir() + L"\\update.json");
    out += L"Update state: " + (upd.empty() ? std::wstring(L"never checked") : Utf8ToWide(upd)) + L"\n\n";

    out += L"Players:\n";
    for (const Player& p : Players()) {
        bool up = !PidsOfExes(p.exes).empty();
        std::wstring exe = FindPlayerExe(p);
        bool lnk = GetFileAttributesW(SourceShortcutPath(p).c_str()) != INVALID_FILE_ATTRIBUTES;
        out += L"  " + p.name + L" [" + Utf8ToWide(p.id) + L", " + Utf8ToWide(p.driver) + L"]: " +
               (up ? L"RUNNING" : L"not running") + L"; installed at " + (exe.empty() ? std::wstring(L"not found") : exe) +
               L"; source name '" + SourceName(p) + L"', Start menu shortcut " + (lnk ? L"yes" : L"no") + L"\n";
        if (up) {
            std::vector<std::wstring> files = OpenAudioFiles(p.exes);
            AudioState audio = GetAudioState(PidsOfExes(p.exes));
            out += std::wstring(L"      audio session: ") +
                   (audio == AudioState::Playing ? L"active (playing)" : audio == AudioState::Idle ? L"idle (paused or stopped)" : L"none") + L"\n";
            out += L"      open audio files: " + std::to_wstring(files.size()) + L"\n";
            for (size_t i = 0; i < files.size() && i < 12; ++i) out += L"        " + files[i] + L"\n";
        }
        if (up && p.driver == "generic")
            for (const PlayerWindow& w : FindPlayerWindows(p.exes)) out += L"      window title seen: \"" + w.title + L"\"\n";
    }
    out += L"\n";
    for (const wchar_t* name : {L"watcher.log", L"bridge.log", L"bridge-winamp.log", L"update.log"})
        out += std::wstring(L"--- ") + name + L" (last lines) ---\n" + Tail(name, 8);

    std::wstring path = DataDir() + L"\\status.txt";
    WriteAllBom(path, WideToUtf8(out));
    OpenInNotepad(path);
}

void OpenConfig() {
    std::wstring path = DataDir() + L"\\config.json";
    if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) {
        std::string players;
        for (const Player& p : Players()) players += std::string(players.empty() ? "" : ", ") + "\"" + p.id + "\"";
        std::string tmpl =
            "{\n"
            "  \"language\": \"auto\",\n"
            "  \"check_updates\": true,\n"
            "  \"update_interval_hours\": 24,\n"
            "  \"players\": [" + players + "],\n"
            "  \"source_names\": {},\n"
            "  \"start_menu_shortcuts\": true,\n"
            "  \"no_track_title\": \"\",\n"
            "  \"custom_players\": {}\n"
            "}\n";
        HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            DWORD w = 0;
            WriteFile(h, tmpl.data(), static_cast<DWORD>(tmpl.size()), &w, nullptr);
            CloseHandle(h);
        }
    }
    OpenInNotepad(path);
}

}  // namespace wmpb
