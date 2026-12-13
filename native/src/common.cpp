#include "common.h"

#include <shlobj.h>

#include <cstdarg>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <vector>

namespace wmpb {

std::wstring Utf8ToWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &w[0], n);
    return w;
}

std::string WideToUtf8(const std::wstring& s) {
    if (s.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string u(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &u[0], n, nullptr, nullptr);
    return u;
}

const std::wstring& DataDir() {
    static const std::wstring dir = [] {
        std::wstring base;
        PWSTR known = nullptr;
        if (SUCCEEDED(SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &known)) && known) {
            base = known;
            CoTaskMemFree(known);
        } else {
            base = L".";
        }
        std::wstring d = base + L"\\wmp-smtc-bridge" + kSuffix;
        CreateDirectoryW(d.c_str(), nullptr);
        return d;
    }();
    return dir;
}

std::wstring ExePath() {
    std::wstring buf(MAX_PATH, L'\0');
    for (;;) {
        DWORD n = GetModuleFileNameW(nullptr, &buf[0], static_cast<DWORD>(buf.size()));
        if (n == 0) return std::wstring();
        if (n < buf.size()) {
            buf.resize(n);
            return buf;
        }
        buf.resize(buf.size() * 2);
    }
}

// ---------------------------------------------------------------- configuration
static std::string ReadFileUtf8(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return std::string();
    std::string data;
    char buf[4096];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) data.append(buf, got);
    CloseHandle(h);
    return data;
}

const Json& Config() {
    static const Json cfg = [] {
        Json j;
        std::string text = ReadFileUtf8(DataDir() + L"\\config.json");
        if (text.empty()) return Json();
        std::string err;
        if (!ParseJson(text, j, &err) || j.type != Json::Type::Object) return Json();
        return j;
    }();
    return cfg;
}

std::wstring CfgString(const char* key, const std::wstring& def) {
    const Json* v = Config().Get(key);
    return (v && v->type == Json::Type::String && !v->string.empty()) ? Utf8ToWide(v->string) : def;
}

bool CfgBool(const char* key, bool def) { return Config().BoolOr(key, def); }

// ---------------------------------------------------------------- language and texts
const std::wstring& UiLanguage() {
    static const std::wstring lang = [] {
        std::wstring want = ToLower(CfgString("language", L"auto"));
        if (want == L"pl" || want == L"en") return want;
        return (GetUserDefaultUILanguage() & 0x3FF) == LANG_POLISH ? std::wstring(L"pl") : std::wstring(L"en");
    }();
    return lang;
}

namespace {
struct Text {
    const char* key;
    const wchar_t* en;
    const wchar_t* pl;
};

const Text kTexts[] = {
    {"installed",
     L"{app} {ver} is installed and running in the background.\n\n"
     L"It starts with Windows and connects your music players to the Windows media controls "
     L"while the player is open.\n\nAutostart entry: {lnk}\nSource shortcuts: {names}\nLogs: {data}\n\n"
     L"Run this program again to uninstall or repair.",
     L"{app} {ver} jest zainstalowany i działa w tle.\n\n"
     L"Uruchamia się razem z Windows i łączy Twoje odtwarzacze muzyki z kontrolkami multimediów "
     L"Windows, gdy odtwarzacz jest otwarty.\n\nWpis autostartu: {lnk}\nSkróty źródeł: {names}\nLogi: {data}\n\n"
     L"Uruchom ten program ponownie, żeby odinstalować albo naprawić."},
    {"uninstalled",
     L"{app} has been uninstalled.\n\nAutostart entry removed: {removed}.\n"
     L"Start menu shortcuts removed: {shortcuts}.\nStopped processes: {killed}.\n\n"
     L"You can now delete the exe. Logs and cache stay in:\n{data}",
     L"{app} został odinstalowany.\n\nUsunięto wpis autostartu: {removed}.\n"
     L"Usunięto skróty z menu Start: {shortcuts}.\nZatrzymane procesy: {killed}.\n\n"
     L"Możesz teraz usunąć plik exe. Logi i pamięć podręczna zostają w:\n{data}"},
    {"yes", L"yes", L"tak"},
    {"no", L"no", L"nie"},
    {"not_installed", L"it was not installed", L"nie był zainstalowany"},
    {"already",
     L"{app} is already installed.\n\nYes - uninstall (remove autostart and stop it)\n"
     L"No - repair (register this copy again and restart it)\nCancel - do nothing",
     L"{app} jest już zainstalowany.\n\nTak - odinstaluj (usuń z autostartu i zatrzymaj)\n"
     L"Nie - napraw (zarejestruj tę kopię ponownie i uruchom od nowa)\nAnuluj - nic nie rób"},
    {"failed", L"{app} failed:\n\n{err}\n\nDetails: {log}", L"{app}: wystąpił błąd:\n\n{err}\n\nSzczegóły: {log}"},
    {"launch_fail", L"{player} was not found on this computer.", L"Nie znaleziono programu {player} na tym komputerze."},
    {"no_track", L"No track", L"Brak utworu"},
    {"confirm_uninstall",
     L"Uninstall {app}?\n\nIt will be removed from autostart, the Start menu source shortcuts will be "
     L"deleted and the running processes stopped.",
     L"Odinstalować {app}?\n\nProgram zostanie usunięty z autostartu, skróty źródeł w menu Start zostaną "
     L"skasowane, a działające procesy zatrzymane."},
    {"delete_files", L"Also delete the exe file and the logs, settings and cache?\n\n{data}",
     L"Usunąć też plik exe oraz logi, ustawienia i pamięć podręczną?\n\n{data}"},
    {"files_deleted", L"The exe file and the data folder are being deleted.",
     L"Plik exe i folder z danymi są usuwane."},
    {"update_available",
     L"A new version of {app} is available: {new} (you have {ver}).\n\nYes - open the download page\n"
     L"No - remind me later\nCancel - skip this version",
     L"Dostępna jest nowa wersja programu {app}: {new} (masz {ver}).\n\nTak - otwórz stronę pobierania\n"
     L"Nie - przypomnij później\nAnuluj - pomiń tę wersję"},
    {"update_none", L"You have the latest version of {app} ({ver}).",
     L"Masz najnowszą wersję programu {app} ({ver})."},
    {"update_fail",
     L"Could not check for updates (no internet connection or GitHub is not reachable).\n\nDetails: {log}",
     L"Nie udało się sprawdzić aktualizacji (brak internetu albo GitHub jest niedostępny).\n\nSzczegóły: {log}"},
    {"dump_ok", L"UI dump saved to:\n{path}", L"Zrzut interfejsu zapisano w:\n{path}"},
    {"dump_fail", L"Windows Media Player window not found.\nStart WMP, play a track and try again.",
     L"Nie znaleziono okna Windows Media Playera.\nUruchom WMP, włącz utwór i spróbuj ponownie."},
    {"bridge_unsupported",
     L"The player '{player}' is not supported by this build yet.",
     L"Odtwarzacz '{player}' nie jest jeszcze obsługiwany w tej wersji."},
};
}  // namespace

std::wstring Tr(const char* key, std::initializer_list<std::pair<const wchar_t*, std::wstring>> args) {
    std::wstring text = key ? std::wstring(key, key + std::strlen(key)) : std::wstring();
    bool pl = UiLanguage() == L"pl";
    for (const Text& t : kTexts) {
        if (std::strcmp(t.key, key) == 0) {
            text = pl ? t.pl : t.en;
            break;
        }
    }
    text = ReplaceAll(text, L"{app}", kAppName);
    text = ReplaceAll(text, L"{ver}", kVersion);
    for (const auto& kv : args) text = ReplaceAll(text, std::wstring(L"{") + kv.first + L"}", kv.second);
    return text;
}

// ---------------------------------------------------------------- log
namespace {
HANDLE g_log = INVALID_HANDLE_VALUE;
}

void OpenLog(const std::wstring& fileName) {
    std::wstring path = DataDir() + L"\\" + fileName;
    WIN32_FILE_ATTRIBUTE_DATA info{};
    if (GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &info) && info.nFileSizeLow > 1000000) {
        std::wstring old = path + L".old";
        DeleteFileW(old.c_str());
        MoveFileW(path.c_str(), old.c_str());
    }
    g_log = CreateFileW(path.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                        OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
}

void Log(const std::wstring& line) {
    if (g_log == INVALID_HANDLE_VALUE) return;
    SYSTEMTIME st;
    GetLocalTime(&st);
    wchar_t stamp[32];
    swprintf(stamp, 32, L"[%02d:%02d:%02d] ", st.wHour, st.wMinute, st.wSecond);
    std::string utf8 = WideToUtf8(std::wstring(stamp) + line) + "\r\n";
    DWORD written = 0;
    WriteFile(g_log, utf8.data(), static_cast<DWORD>(utf8.size()), &written, nullptr);
}

void Logf(const wchar_t* format, ...) {
    wchar_t buf[1024];
    va_list args;
    va_start(args, format);
    _vsnwprintf_s(buf, _countof(buf), _TRUNCATE, format, args);
    va_end(args);
    Log(buf);
}

int MsgBox(const std::wstring& text, UINT flags) {
    return MessageBoxW(nullptr, text.c_str(), kAppName, flags | MB_SETFOREGROUND);
}

// ---------------------------------------------------------------- registry
bool RegisterAppId(const std::wstring& appId, const std::wstring& displayName) {
    std::wstring key = L"Software\\Classes\\AppUserModelId\\" + appId;
    HKEY h = nullptr;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, key.c_str(), 0, nullptr, 0, KEY_SET_VALUE, nullptr, &h, nullptr) !=
        ERROR_SUCCESS)
        return false;
    LONG r = RegSetValueExW(h, L"DisplayName", 0, REG_SZ, reinterpret_cast<const BYTE*>(displayName.c_str()),
                            static_cast<DWORD>((displayName.size() + 1) * sizeof(wchar_t)));
    RegCloseKey(h);
    return r == ERROR_SUCCESS;
}

bool UnregisterAppId(const std::wstring& appId) {
    std::wstring key = L"Software\\Classes\\AppUserModelId\\" + appId;
    return RegDeleteTreeW(HKEY_CURRENT_USER, key.c_str()) == ERROR_SUCCESS;
}

// ---------------------------------------------------------------- STA helper
namespace {
struct StaCall {
    void (*fn)(void*);
    void* arg;
};
DWORD WINAPI StaThread(LPVOID p) {
    auto* call = static_cast<StaCall*>(p);
    HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    call->fn(call->arg);
    if (SUCCEEDED(hr)) CoUninitialize();
    return 0;
}
}  // namespace

void RunInSta(void (*fn)(void*), void* arg) {
    StaCall call{fn, arg};
    HANDLE t = CreateThread(nullptr, 0, StaThread, &call, 0, nullptr);
    if (!t) return;
    WaitForSingleObject(t, INFINITE);
    CloseHandle(t);
}

}  // namespace wmpb
