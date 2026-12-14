#include "generic.h"

#include "audio.h"
#include "media.h"
#include "openfiles.h"

namespace wmpb {

namespace {
constexpr UINT kWmAppCommand = 0x0319;
const std::pair<const char*, int> kAppCommands[] = {{"next", 11}, {"previous", 12}, {"play", 14}, {"pause", 14}};

std::wstring ImagePath(DWORD pid) {
    HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!p) return std::wstring();
    wchar_t buf[1024];
    DWORD size = 1024;
    std::wstring path = QueryFullProcessImageNameW(p, 0, buf, &size) ? std::wstring(buf) : std::wstring();
    CloseHandle(p);
    return path;
}

struct EnumData {
    const std::vector<std::wstring>* exes;
    std::vector<PlayerWindow>* out;
};

BOOL CALLBACK EnumProc(HWND hwnd, LPARAM lp) {
    auto* d = reinterpret_cast<EnumData*>(lp);
    if (!IsWindowVisible(hwnd) || GetWindow(hwnd, GW_OWNER) != nullptr) return TRUE;
    int len = GetWindowTextLengthW(hwnd);
    if (len <= 0) return TRUE;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    std::wstring path = ImagePath(pid);
    if (path.empty()) return TRUE;
    std::wstring name = ToLower(FileName(path));
    bool mine = false;
    for (const auto& e : *d->exes) mine = mine || e == name;
    if (!mine) return TRUE;
    std::wstring title(static_cast<size_t>(len) + 1, L'\0');
    int got = GetWindowTextW(hwnd, &title[0], len + 1);
    title.resize(got > 0 ? static_cast<size_t>(got) : 0);
    d->out->push_back({hwnd, title, path});
    return TRUE;
}

SelTags ReadSelTags(const std::wstring& path) {
    TrackInfo t = ReadTags(path);
    SelTags s;
    s.title = t.title;
    s.artist = t.artist;
    s.album = t.album;
    s.duration = t.duration;
    return s;
}
}  // namespace

std::vector<PlayerWindow> FindPlayerWindows(const std::vector<std::wstring>& exeNames) {
    std::vector<PlayerWindow> out;
    EnumData d{&exeNames, &out};
    EnumWindows(EnumProc, reinterpret_cast<LPARAM>(&d));
    return out;
}

GenericDriver::GenericDriver(const Player& player)
    : player_(player), selector_(ReadSelTags, [](const std::wstring& s) { Log(s); }) {
    std::wstring err;
    if (!regex_.Compile(player.titleRegex.empty() ? std::wstring(L"^(?P<text>.+)$") : player.titleRegex, &err))
        Logf(L"Invalid title_regex for '%s': %s", player.name.c_str(), err.c_str());
    if (!player.pausedRegex.empty()) {
        hasPaused_ = paused_.Compile(player.pausedRegex, &err);
        if (!hasPaused_) Logf(L"Invalid paused_regex for '%s': %s", player.name.c_str(), err.c_str());
    }
}

PlayerState GenericDriver::Poll() {
    PlayerState s;
    std::vector<DWORD> pids = PidsOfExes(player_.exes);
    s.present = !pids.empty();
    if (!s.present) return s;

    ParsedTitle info;
    bool matched = false;
    for (const PlayerWindow& w : FindPlayerWindows(player_.exes)) {
        path_ = w.exePath;
        if (ParseTitle(regex_, hasPaused_ ? &paused_ : nullptr, w.title, info)) {
            hwnd_ = w.hwnd;
            matched = true;
            break;
        }
        if (!hwnd_) hwnd_ = w.hwnd;
    }
    if (!matched) return s;  // idle or stopped: stopped = true, no key

    std::vector<std::wstring> extra;
    if (!info.artist.empty()) extra.push_back(info.artist);
    if (!info.title.empty()) extra.push_back(info.title);
    double now = std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
    s.file = selector_.Update(OpenAudioFiles(player_.exes), info.text, -1, now, extra);
    s.title = info.text;
    s.key = L"text:" + info.text;
    s.playing = !info.paused;  // the title says "paused" (if the pattern knows how)...
    if (GetAudioState(pids) == AudioState::Idle) s.playing = false;  // ...and Windows says nothing is playing
    s.stopped = false;
    return s;
}

void GenericDriver::Command(const std::string& name) {
    for (const auto& c : player_.cli) {
        if (c.first == name && !path_.empty()) {
            std::wstring cmd = L"\"" + path_ + L"\" " + c.second;
            std::vector<wchar_t> buf(cmd.begin(), cmd.end());
            buf.push_back(L'\0');
            STARTUPINFOW si{};
            si.cb = sizeof(si);
            PROCESS_INFORMATION pi{};
            if (CreateProcessW(path_.c_str(), buf.data(), nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) {
                CloseHandle(pi.hThread);
                CloseHandle(pi.hProcess);
            }
            return;
        }
    }
    for (const auto& c : kAppCommands) {
        if (name == c.first && hwnd_)
            PostMessageW(hwnd_, kWmAppCommand, reinterpret_cast<WPARAM>(hwnd_), static_cast<LPARAM>(c.second) << 16);
    }
}

std::wstring GenericDriver::ExePath() {
    if (path_.empty()) {
        auto wins = FindPlayerWindows(player_.exes);
        if (!wins.empty()) path_ = wins[0].exePath;
    }
    return path_;
}

}  // namespace wmpb
