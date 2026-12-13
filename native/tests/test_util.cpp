// Plain-assert tests of the pure helpers. Built by CMake (target util_tests) and runnable on any OS.
#include <cstdio>
#include <cstdlib>

#include <map>

#include "../src/playerdefs.h"
#include "../src/selector.h"
#include "../src/titles.h"
#include "../src/util.h"

using namespace wmpb;

static int g_failed = 0;
#define CHECK(cond)                                                          \
    do {                                                                     \
        if (!(cond)) {                                                       \
            std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);      \
            ++g_failed;                                                      \
        }                                                                    \
    } while (0)


// ---------------------------------------------------------------- releases
static void TestRelease() {
    std::wstring v, u;
    const std::string repo = "dsg-arch-pl/wmp-smtc-bridge";
    CHECK(ParseRelease("{\"tag_name\":\"v1.4.0\",\"html_url\":\"https://github.com/dsg-arch-pl/wmp-smtc-bridge/releases/tag/v1.4.0\"}", repo, v, u));
    CHECK(v == L"1.4.0" && u == L"https://github.com/dsg-arch-pl/wmp-smtc-bridge/releases/tag/v1.4.0");
    CHECK(!ParseRelease("{\"tag_name\":\"v1.4.0\",\"html_url\":\"https://evil.example/x\"}", repo, v, u));
    CHECK(!ParseRelease("{\"tag_name\":\"v1.4.0\",\"draft\":true,\"html_url\":\"https://github.com/dsg-arch-pl/wmp-smtc-bridge/x\"}", repo, v, u));
    CHECK(!ParseRelease("{\"tag_name\":\"nightly\",\"html_url\":\"https://github.com/dsg-arch-pl/wmp-smtc-bridge/x\"}", repo, v, u));
    CHECK(!ParseRelease("not json", repo, v, u));
}

// ---------------------------------------------------------------- title patterns
static bool Parse(const Player& p, const std::wstring& title, ParsedTitle& out) {
    TitlePattern rx, paused;
    std::wstring err;
    if (!rx.Compile(p.titleRegex, &err)) { std::printf("compile error: %ls\n", err.c_str()); return false; }
    paused.Compile(p.pausedRegex);
    return ParseTitle(rx, p.pausedRegex.empty() ? nullptr : &paused, title, out);
}

static const Player* Find(const std::vector<Player>& v, const char* id) {
    for (const auto& p : v) if (p.id == id) return &p;
    return nullptr;
}

static void TestTitles() {
    std::vector<Player> pl = BuiltinPlayers();
    ParsedTitle t;
    const Player* fb = Find(pl, "foobar2000");
    CHECK(fb && Parse(*fb, L"Artist - Song [foobar2000]", t) && t.text == L"Artist - Song" && !t.paused);
    CHECK(Parse(*fb, L"Artist - Song [paused] [foobar2000]", t) && t.text == L"Artist - Song" && t.paused);
    CHECK(Parse(*fb, L"Artist - Song (paused) [foobar2000]", t) && t.text == L"Artist - Song" && t.paused);
    CHECK(!Parse(*fb, L"foobar2000", t));
    CHECK(!Parse(*fb, L"foobar2000 v2.1.5", t));
    const Player* mb = Find(pl, "musicbee");
    CHECK(Parse(*mb, L"Song - Artist - MusicBee", t) && t.text == L"Song - Artist");
    CHECK(!Parse(*mb, L"MusicBee", t));
    const Player* xm = Find(pl, "xmplay");
    CHECK(Parse(*xm, L"Some Track - XMPlay", t) && t.text == L"Some Track");
    CHECK(!Parse(*xm, L"XMPlay", t));

    // artist / title groups, unsupported syntax
    TitlePattern rx;
    CHECK(rx.Compile(L"^(?P<artist>.+?) :: (?P<title>.+)$"));
    ParsedTitle g;
    CHECK(ParseTitle(rx, nullptr, L"Band :: Song", g) && g.text == L"Band - Song" && g.artist == L"Band" && g.title == L"Song");
    CHECK(!ParseTitle(rx, nullptr, L"no separator", g));
    std::wstring err;
    TitlePattern bad;
    CHECK(!bad.Compile(L"(?<=a)b", &err) && !err.empty());
    CHECK(!bad.Compile(L"(unclosed", &err));
    // a group inside a character class is not a group
    TitlePattern cls;
    CHECK(cls.Compile(L"^[(](?P<text>.+)[)]$"));
    CHECK(ParseTitle(cls, nullptr, L"(abc)", g) && g.text == L"abc");
}

// ---------------------------------------------------------------- player table
static void TestPlayers() {
    Json cfg;
    ParseJson("{\"custom_players\": {"
              "\"My Player!\": {\"exe\": \"MyPlayer.exe\", \"name\": \"My Player\", \"title_regex\": \"^(?P<text>.+)$\"},"
              "\"foobar2000\": {\"paused_regex\": \"PAUSE\"},"
              "\"broken\": {\"name\": \"no exe\"}}}", cfg);
    std::vector<Player> pl = BuildPlayers(cfg);
    const Player* mine = Find(pl, "myplayer");
    CHECK(mine && mine->exes.size() == 1 && mine->exes[0] == L"myplayer.exe");
    CHECK(mine && mine->driver == "generic" && mine->appId == L"MyPlayer" && mine->implemented);
    const Player* fb = Find(pl, "foobar2000");
    CHECK(fb && fb->pausedRegex == L"PAUSE" && fb->exes[0] == L"foobar2000.exe" && !fb->titleRegex.empty());
    CHECK(!Find(pl, "broken"));
    CHECK(BuildPlayers(Json()).size() == BuiltinPlayers().size());
}

// ---------------------------------------------------------------- track selector
static std::map<std::wstring, SelTags> kTags = {
    {L"/m/a.mp3", {L"Alpha", L"Band", L"First", 200.0}},
    {L"/m/b.mp3", {L"Beta", L"Band", L"First", 180.0}},
    {L"/m/c.mp3", {L"Gamma", L"Other", L"Second", 150.0}},
};
static TrackSelector NewSelector() {
    return TrackSelector([](const std::wstring& f) { return kTags.at(f); });
}
static std::vector<std::wstring> F(std::initializer_list<const wchar_t*> names) {
    std::vector<std::wstring> v;
    for (auto n : names) v.push_back(std::wstring(L"/m/") + n);
    return v;
}

static void TestSelector() {
    {
        TrackSelector s = NewSelector();
        CHECK(s.Update(F({L"a.mp3"}), L"", -1, 0) == L"/m/a.mp3");  // single open file
    }
    {
        TrackSelector s = NewSelector();
        CHECK(s.Update(F({L"a.mp3", L"b.mp3", L"c.mp3"}), L"Beta", -1, 0) == L"/m/b.mp3");
    }
    {
        TrackSelector s = NewSelector();  // artist text alone is ambiguous
        CHECK(s.Update(F({L"a.mp3", L"b.mp3"}), L"Band", -1, 0).empty());
    }
    {
        TrackSelector s = NewSelector();  // Now Playing view: only scanned texts
        CHECK(s.Update(F({L"a.mp3", L"c.mp3"}), L"", -1, 0, {L"First", L"Alpha", L"Save list"}) == L"/m/a.mp3");
    }
    {
        TrackSelector s = NewSelector();  // a change needs two confirmations
        auto f = F({L"a.mp3", L"b.mp3"});
        CHECK(s.Update(f, L"Alpha", -1, 0) == L"/m/a.mp3");
        CHECK(s.Update(f, L"Beta", -1, 1) == L"/m/a.mp3");
        CHECK(s.Update(f, L"Beta", -1, 2) == L"/m/b.mp3");
    }
    {
        TrackSelector s = NewSelector();  // a lost file resets after three polls
        CHECK(s.Update(F({L"a.mp3", L"b.mp3"}), L"Alpha", -1, 0) == L"/m/a.mp3");
        auto onlyB = F({L"b.mp3", L"c.mp3"});
        CHECK(s.Update(onlyB, L"", -1, 1) == L"/m/a.mp3");
        CHECK(s.Update(onlyB, L"", -1, 2) == L"/m/a.mp3");
        CHECK(s.Update(onlyB, L"Beta", -1, 3) == L"/m/b.mp3");
    }
    {
        TrackSelector s = NewSelector();  // position beyond the length forgets the track
        auto f = F({L"a.mp3", L"b.mp3"});
        s.Update(f, L"Alpha", 10.0, 0);
        CHECK(s.Update(f, L"", 999.0, 100.0).empty());  // remembered texts expired by then
    }
}

int main() {
    TestRelease();
    TestTitles();
    TestPlayers();
    TestSelector();

    // strings and paths
    CHECK(ToLower(L"WinAmp.EXE") == L"winamp.exe");
    CHECK(Trim(L"  a b \t") == L"a b");
    CHECK(ReplaceAll(L"{a} and {a}", L"{a}", L"x") == L"x and x");
    CHECK(FileName(L"C:\\music\\song.mp3") == L"song.mp3");
    CHECK(FileName(L"/music/song.mp3") == L"song.mp3");
    CHECK(FileStem(L"C:\\music\\song.name.mp3") == L"song.name");
    CHECK(FileExt(L"C:\\music\\SONG.MP3") == L".mp3");
    CHECK(FileExt(L"C:\\music\\noext") == L"");
    CHECK(FolderOf(L"C:\\music\\song.mp3") == L"C:\\music");
    CHECK(IsAudioExtension(L".flac") && !IsAudioExtension(L".txt"));

    // "Artist - Title"
    std::wstring a, t;
    CHECK(SplitArtistTitle(L"Band - Song", a, t) && a == L"Band" && t == L"Song");
    CHECK(!SplitArtistTitle(L"Just a title", a, t) && a.empty() && t == L"Just a title");
    CHECK(!SplitArtistTitle(L" - Song", a, t));

    // versions
    CHECK(ParseVersion(L"v1.3.0") == (std::vector<int>{1, 3, 0}));
    CHECK(ParseVersion(L"2.0.0-rc1") == (std::vector<int>{2, 0, 0}));
    CHECK(ParseVersion(L"garbage").empty());
    CHECK(IsNewerVersion(L"1.3.0", L"1.2.0"));
    CHECK(!IsNewerVersion(L"1.3", L"1.3.0"));
    CHECK(IsNewerVersion(L"1.10", L"1.9.9"));
    CHECK(!IsNewerVersion(L"", L"1.0"));

    // JSON
    Json j;
    std::string err;
    const char* doc =
        "\xEF\xBB\xBF{ \"language\": \"pl\", \"check_updates\": true, \"hours\": 24.5,"
        "  \"players\": [\"wmp\", \"winamp\"], \"source_names\": {\"winamp\": \"Win\\u0105mp\"},"
        "  \"esc\": \"a\\\"b\\\\c\\n\", \"emoji\": \"\\ud83d\\ude00\", \"nothing\": null }";
    CHECK(ParseJson(doc, j, &err));
    CHECK(j.StringOr("language", "") == "pl");
    CHECK(j.BoolOr("check_updates", false));
    CHECK(j.NumberOr("hours", 0) == 24.5);
    const Json* players = j.Get("players");
    CHECK(players && players->array.size() == 2 && players->array[1].string == "winamp");
    const Json* names = j.Get("source_names");
    CHECK(names && names->StringOr("winamp", "") == "Win\xC4\x85mp");
    CHECK(j.StringOr("esc", "") == "a\"b\\c\n");
    CHECK(j.StringOr("emoji", "") == "\xF0\x9F\x98\x80");
    CHECK(j.Get("nothing") && j.Get("nothing")->type == Json::Type::Null);
    CHECK(j.StringOr("missing", "def") == "def");

    CHECK(!ParseJson("{\"a\": }", j, &err) && !err.empty());
    CHECK(!ParseJson("[1, 2", j, &err));
    CHECK(!ParseJson("{} trailing", j, &err));
    CHECK(ParseJson("[]", j) && j.type == Json::Type::Array);
    CHECK(ParseJson("{}", j) && j.type == Json::Type::Object);

    if (g_failed == 0) std::puts("all util tests passed");
    return g_failed == 0 ? 0 : 1;
}
