#include "players.h"

#include <windows.h>

#include "common.h"

namespace wmpb {

const std::vector<Player>& Players() {
    static const std::vector<Player> players = BuildPlayers(Config(), Utf8ToWide);
    return players;
}

const Player* FindPlayer(const std::string& id) {
    for (const Player& p : Players())
        if (p.id == id) return &p;
    return nullptr;
}

std::wstring SourceName(const Player& p) {
    const Json* names = Config().Get("source_names");
    if (names) {
        std::string v = names->StringOr(p.id, "");
        if (!v.empty()) return Utf8ToWide(v);
    }
    return p.name;
}

bool MatchesExe(const Player& p, const std::wstring& lowerExeName) {
    for (const auto& e : p.exes)
        if (e == lowerExeName) return true;
    return false;
}

std::vector<std::string> EnabledPlayers() {
    std::vector<std::string> out;
    const Json* wanted = Config().Get("players");
    for (const Player& p : Players()) {
        if (!p.implemented) continue;
        bool ok = true;
        if (wanted && wanted->type == Json::Type::Array) {
            ok = false;
            for (const Json& item : wanted->array)
                if (item.type == Json::Type::String && item.string == p.id) ok = true;
        }
        if (ok) out.push_back(p.id);
    }
    return out;
}

static std::wstring RegDefaultString(HKEY hive, const std::wstring& subkey) {
    wchar_t buf[1024];
    DWORD size = sizeof(buf);
    if (RegGetValueW(hive, subkey.c_str(), nullptr, RRF_RT_REG_SZ, nullptr, buf, &size) != ERROR_SUCCESS)
        return std::wstring();
    return buf;
}

static bool IsFile(const std::wstring& path) {
    DWORD a = GetFileAttributesW(path.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static std::wstring Unquote(std::wstring s) {
    s = Trim(s);
    if (s.size() >= 2 && s.front() == L'"' && s.back() == L'"') s = s.substr(1, s.size() - 2);
    return s;
}

std::wstring FindPlayerExe(const Player& p) {
    std::vector<std::wstring> candidates;
    for (const auto& exe : p.exes) {
        std::wstring sub = L"Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\" + exe;
        candidates.push_back(Unquote(RegDefaultString(HKEY_CURRENT_USER, sub)));
        candidates.push_back(Unquote(RegDefaultString(HKEY_LOCAL_MACHINE, sub)));
    }
    if (p.id == "winamp") {  // the Winamp installer stores its folder as the default value
        std::wstring dir = Unquote(RegDefaultString(HKEY_CURRENT_USER, L"Software\\Winamp"));
        if (!dir.empty()) candidates.push_back(dir + L"\\" + p.exes[0]);
    }
    for (const wchar_t* env : {L"ProgramFiles", L"ProgramFiles(x86)", L"ProgramW6432", L"LOCALAPPDATA"}) {
        wchar_t base[MAX_PATH];
        DWORD n = GetEnvironmentVariableW(env, base, MAX_PATH);
        if (n == 0 || n >= MAX_PATH) continue;
        for (const auto& exe : p.exes) candidates.push_back(std::wstring(base) + L"\\" + p.folder + L"\\" + exe);
    }
    for (const auto& c : candidates)
        if (!c.empty() && IsFile(c)) return c;
    return std::wstring();
}

}  // namespace wmpb
