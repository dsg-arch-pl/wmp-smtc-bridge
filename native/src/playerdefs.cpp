#include "playerdefs.h"

#include <cwctype>

namespace wmpb {

static Player Make(const char* id, std::vector<std::wstring> exes, const wchar_t* cls, const wchar_t* appId,
                   const wchar_t* name, const wchar_t* folder, const char* driver) {
    Player p;
    p.id = id;
    p.exes = std::move(exes);
    p.windowClass = cls;
    p.appId = appId;
    p.name = name;
    p.folder = folder;
    p.driver = driver;
    p.implemented = true;
    return p;
}

std::vector<Player> BuiltinPlayers() {
    std::vector<Player> v;
    v.push_back(Make("wmp", {L"wmplayer.exe"}, L"WMPlayerApp", L"WindowsMediaPlayer", L"Windows Media Player",
                     L"Windows Media Player", "wmp"));
    v.push_back(Make("winamp", {L"winamp.exe"}, L"Winamp v1.x", L"Winamp", L"Winamp", L"Winamp", "winamp"));
    v.push_back(Make("wacup", {L"wacup.exe"}, L"Winamp v1.x", L"WACUP", L"WACUP", L"WACUP", "winamp"));

    // Generic players: title patterns in the Python flavour (see titles.h). The title formats
    // depend on the player's settings, so they can be overridden in config.json.
    Player f = Make("foobar2000", {L"foobar2000.exe"}, L"", L"foobar2000", L"foobar2000", L"foobar2000", "generic");
    f.titleRegex = L"^(?!foobar2000(?: v[\\d.]+)?$)(?P<text>.+?)(?:\\s*\\[foobar2000[^\\]]*\\])?$";
    f.pausedRegex = L"(?i)\\bpaused\\b";
    f.cli = {{"play", L"/playpause"}, {"pause", L"/playpause"}, {"next", L"/next"}, {"previous", L"/prev"}};
    v.push_back(f);

    Player m = Make("musicbee", {L"musicbee.exe"}, L"", L"MusicBee", L"MusicBee", L"MusicBee", "generic");
    m.titleRegex = L"^(?!MusicBee$)(?P<text>.+?)(?:\\s+-\\s+MusicBee)?$";
    m.pausedRegex = L"(?i)\\bpaused\\b";
    v.push_back(m);

    Player x = Make("xmplay", {L"xmplay.exe"}, L"", L"XMPlay", L"XMPlay", L"XMPlay", "generic");
    x.titleRegex = L"^(?!XMPlay$)(?P<text>.+?)(?:\\s+-\\s+XMPlay)?$";
    x.pausedRegex = L"(?i)\\bpaused\\b";
    v.push_back(x);
    return v;
}

static std::wstring Widen(const std::string& utf8) {
    // config strings are UTF-8; this pure layer only needs ASCII-safe handling of the ids,
    // other text is converted by the Windows layer, so keep non-ASCII bytes as Latin-1 here
    return WidenAscii(utf8);
}

static std::string SanitizeId(const std::string& raw) {
    std::string out;
    for (char c : raw) {
        char l = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        if ((l >= 'a' && l <= 'z') || (l >= '0' && l <= '9') || l == '_' || l == '-') out += l;
    }
    return out;
}

static std::wstring AppIdFrom(const std::wstring& name, const std::string& id) {
    std::wstring out;
    for (wchar_t c : name)
        if ((c >= L'a' && c <= L'z') || (c >= L'A' && c <= L'Z') || (c >= L'0' && c <= L'9') || c == L'.') out += c;
    return out.empty() ? Widen(id) : out;
}

std::vector<Player> BuildPlayers(const Json& config, std::wstring (*widen)(const std::string&)) {
    auto W = [widen](const std::string& s) { return widen ? widen(s) : WidenAscii(s); };
    std::vector<Player> players = BuiltinPlayers();
    const Json* custom = config.Get("custom_players");
    if (!custom || custom->type != Json::Type::Object) return players;

    for (const auto& kv : custom->object) {
        const Json& c = kv.second;
        std::string id = SanitizeId(kv.first);
        if (id.empty() || c.type != Json::Type::Object) continue;

        Player* p = nullptr;
        for (auto& existing : players)
            if (existing.id == id) p = &existing;
        const Json* exe = c.Get("exe");
        bool hasExe = exe && ((exe->type == Json::Type::String && !exe->string.empty()) ||
                              (exe->type == Json::Type::Array && !exe->array.empty()));
        if (!p && !hasExe) continue;  // a new player needs at least its exe; presets can be tweaked without it

        bool isNew = (p == nullptr);
        if (isNew) {
            players.emplace_back();
            p = &players.back();
            p->id = id;
            p->driver = "generic";
            p->implemented = true;
        }
        if (hasExe) {
            p->exes.clear();
            if (exe->type == Json::Type::String) p->exes.push_back(ToLower(W(exe->string)));
            else
                for (const Json& e : exe->array)
                    if (e.type == Json::Type::String) p->exes.push_back(ToLower(W(e.string)));
        }
        auto str = [&c, &W](const char* key, std::wstring& target) {
            const Json* v = c.Get(key);
            if (v && v->type == Json::Type::String) target = W(v->string);
        };
        str("name", p->name);
        str("app_id", p->appId);
        str("folder", p->folder);
        str("window_class", p->windowClass);
        str("title_regex", p->titleRegex);
        str("paused_regex", p->pausedRegex);
        const Json* drv = c.Get("driver");
        if (drv && drv->type == Json::Type::String && !drv->string.empty()) p->driver = drv->string;
        const Json* cli = c.Get("cli");
        if (cli && cli->type == Json::Type::Object)
            for (const auto& b : cli->object)
                if (b.second.type == Json::Type::String) {
                    bool replaced = false;
                    for (auto& e : p->cli)
                        if (e.first == b.first) { e.second = W(b.second.string); replaced = true; }
                    if (!replaced) p->cli.emplace_back(b.first, W(b.second.string));
                }
        if (p->name.empty()) p->name = W(id);
        if (p->appId.empty()) p->appId = AppIdFrom(p->name, id);
        if (p->folder.empty()) p->folder = p->name;
    }
    return players;
}

}  // namespace wmpb
