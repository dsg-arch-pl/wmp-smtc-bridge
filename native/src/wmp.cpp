#include "wmp.h"

#include <unknwn.h>

#include <UIAutomation.h>
#include <oleauto.h>

#include <cwchar>

#include <winrt/base.h>

#include "audio.h"
#include "media.h"
#include "openfiles.h"

namespace wmpb {

namespace {

constexpr UINT kWmAppCommand = 0x0319;
const std::pair<const char*, int> kAppCommands[] = {{"next", 11}, {"previous", 12}, {"play", 14}, {"pause", 14}};
// Looking for controls (and, in views without the 'metadata' box, for the texts of the window) walks WMP's
// UI Automation tree. WMP answers every call on its own UI thread, so a walk is limited in elements and time
// and is repeated only when something is still missing.
constexpr double kLocateEvery = 3.0;    // seconds between walks while something is missing
constexpr double kLocateSlow = 15.0;    // ... after three walks that found nothing new
constexpr int kWalkDepth = 40;
constexpr int kWalkNodes = 6000;
constexpr double kWalkSeconds = 1.2;

SelTags ReadSelTags(const std::wstring& path) {
    TrackInfo t = ReadTags(path);
    SelTags s;
    s.title = t.title;
    s.artist = t.artist;
    s.album = t.album;
    s.duration = t.duration;
    return s;
}

// "0:13" / "1:02:03" / "13,5" -> seconds, -1 on failure
double ParseSeconds(std::wstring text) {
    text = Trim(text);
    if (text.empty()) return -1;
    for (auto& c : text)
        if (c == L',') c = L'.';
    double total = 0;
    size_t start = 0;
    for (;;) {
        size_t colon = text.find(L':', start);
        std::wstring part = text.substr(start, colon == std::wstring::npos ? std::wstring::npos : colon - start);
        wchar_t* end = nullptr;
        double v = wcstod(part.c_str(), &end);
        if (part.empty() || end == part.c_str()) return -1;
        total = total * 60 + v;
        if (colon == std::wstring::npos) break;
        start = colon + 1;
    }
    return total;
}

std::vector<std::wstring> ConfigNames(const char* key, std::vector<std::wstring> defaults) {
    const Json* v = Config().Get(key);
    if (!v || v->type != Json::Type::Array) return defaults;
    std::vector<std::wstring> out;
    for (const Json& item : v->array)
        if (item.type == Json::Type::String) out.push_back(Utf8ToWide(item.string));
    return out.empty() ? defaults : out;
}

bool InList(const std::vector<std::wstring>& names, const std::wstring& lowerName) {
    for (const auto& n : names)
        if (ToLower(n) == lowerName) return true;
    return false;
}

using Elem = winrt::com_ptr<IUIAutomationElement>;

std::wstring TakeBstr(BSTR b) {
    std::wstring s = b ? std::wstring(b, SysStringLen(b)) : std::wstring();
    SysFreeString(b);
    return s;
}

// The main window of WMP. There can be more than one top-level window of that class (hidden helper
// windows): the visible one is the player.
struct WinSearch {
    HWND visible = nullptr;
    HWND any = nullptr;
};

BOOL CALLBACK EnumWmp(HWND h, LPARAM lp) {
    wchar_t cls[64];
    if (!GetClassNameW(h, cls, 64) || wcscmp(cls, L"WMPlayerApp") != 0) return TRUE;
    auto* s = reinterpret_cast<WinSearch*>(lp);
    if (!s->any) s->any = h;
    if (!s->visible && IsWindowVisible(h)) s->visible = h;
    return TRUE;
}

HWND FindWmpWindow() {
    WinSearch s;
    EnumWindows(EnumWmp, reinterpret_cast<LPARAM>(&s));
    return s.visible ? s.visible : s.any;
}

struct Budget {
    std::chrono::steady_clock::time_point start = std::chrono::steady_clock::now();
    int nodes = 0;
    int maxNodes = kWalkNodes;
    double maxSeconds = kWalkSeconds;
    bool Exceeded() const {
        return nodes >= maxNodes ||
               std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() > maxSeconds;
    }
};

bool IsTextType(CONTROLTYPEID t) {
    return t == UIA_TextControlTypeId || t == UIA_ListItemControlTypeId || t == UIA_DataItemControlTypeId ||
           t == UIA_EditControlTypeId || t == UIA_HyperlinkControlTypeId;
}

// The UI Automation part: one instance lives in the UI thread. Everything is looked up by walking the
// CONTROL VIEW of the tree (as the Python version did); FindFirst / FindAll work on the raw view, which for
// WMP's MSAA-based tree is arranged differently (buttons are not direct children of their group there).
class Uia {
public:
    // What to look for in one walk, and what was found.
    struct Targets {
        std::vector<std::wstring> seekNames, posNames;  // lower case
        bool needSeek = false, needPos = false, needMeta = false, needGroup = false;
        bool collectTexts = false;
        Elem seek, posbox, meta, group;
        std::vector<std::wstring> texts;
        bool Done() const {
            return !needSeek && !needPos && !needMeta && !needGroup && (!collectTexts || texts.size() >= 80);
        }
        bool FoundSomething() const { return seek || posbox || meta || group; }
    };

    bool Init() {
        if (FAILED(CoCreateInstance(__uuidof(CUIAutomation), nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(uia_.put()))))
            return false;
        if (FAILED(uia_->CreateCacheRequest(cache_.put()))) return false;
        if (FAILED(uia_->get_ControlViewWalker(walker_.put()))) return false;
        cache_->AddProperty(UIA_NamePropertyId);
        cache_->AddProperty(UIA_ControlTypePropertyId);
        cache_->AddProperty(UIA_ClassNamePropertyId);
        return true;
    }

    Elem Window(HWND h) {
        Elem e;
        if (!h || FAILED(uia_->ElementFromHandle(h, e.put()))) return nullptr;
        return e;
    }

    // Value of an element with the Value pattern ("" on failure, ok = false).
    std::wstring Value(const Elem& e, bool& ok) {
        ok = false;
        lastError_ = S_OK;
        winrt::com_ptr<IUnknown> unk;
        HRESULT hr = e->GetCurrentPattern(UIA_ValuePatternId, unk.put());
        if (FAILED(hr) || !unk) {
            lastError_ = FAILED(hr) ? hr : E_FAIL;
            return std::wstring();
        }
        auto vp = unk.try_as<IUIAutomationValuePattern>();
        if (!vp) {
            lastError_ = E_NOINTERFACE;
            return std::wstring();
        }
        BSTR b = nullptr;
        hr = vp->get_CurrentValue(&b);
        if (FAILED(hr)) {
            lastError_ = hr;
            return std::wstring();
        }
        ok = true;
        return TakeBstr(b);
    }

    HRESULT LastError() const { return lastError_; }

    // One bounded walk that fills in whatever is still missing (and collects the window texts if asked).
    void Scan(const Elem& root, Targets& t) {
        if (!walker_) return;
        Budget budget;
        ScanWalk(root, 0, budget, t);
    }

    // Lower-case names of the descendants of a group down to maxDepth levels (the transport buttons).
    std::vector<std::wstring> ChildNames(const Elem& group, int maxDepth = 2) {
        std::vector<std::wstring> out;
        if (walker_) CollectNames(group, 1, maxDepth, out);
        return out;
    }

    // The whole tree as text (for --dump-ui): "[Slider] "Szukaj"  class=..." with indentation.
    std::wstring Dump(const Elem& root) {
        std::wstring out;
        if (!walker_) return out;
        Budget budget;
        budget.maxNodes = 5000;
        budget.maxSeconds = 20.0;
        DumpWalk(root, 0, budget, out);
        if (budget.Exceeded()) out += L"... (stopped: node or time limit reached)\r\n";
        return out;
    }

private:
    static bool Contains(const std::vector<std::wstring>& names, const std::wstring& lower) {
        for (const auto& n : names)
            if (n == lower) return true;
        return false;
    }

    void ScanWalk(const Elem& parent, int depth, Budget& budget, Targets& t) {
        if (depth > kWalkDepth || budget.Exceeded() || t.Done()) return;
        Elem child;
        if (FAILED(walker_->GetFirstChildElementBuildCache(parent.get(), cache_.get(), child.put())) || !child) return;
        while (child) {
            ++budget.nodes;
            CONTROLTYPEID type = 0;
            child->get_CachedControlType(&type);
            BSTR nb = nullptr;
            std::wstring name;
            if (SUCCEEDED(child->get_CachedName(&nb))) name = TakeBstr(nb);
            const std::wstring lname = ToLower(Trim(name));

            if (type == UIA_SliderControlTypeId && t.needSeek && Contains(t.seekNames, lname)) {
                t.seek = child;
                t.needSeek = false;
            } else if (type == UIA_EditControlTypeId && t.needPos && Contains(t.posNames, lname)) {
                t.posbox = child;
                t.needPos = false;
            } else if (type == UIA_EditControlTypeId && t.needMeta && lname == L"metadata") {
                t.meta = child;
                t.needMeta = false;
            } else if (type == UIA_GroupControlTypeId && t.needGroup && lname == L"transportbuttongroup") {
                t.group = child;
                t.needGroup = false;
            }
            if (t.collectTexts && IsTextType(type) && t.texts.size() < 80) {
                std::wstring text = Trim(name);
                if (!text.empty() && text.size() < 200) {
                    bool dup = false;
                    for (const auto& x : t.texts) dup = dup || x == text;
                    if (!dup) t.texts.push_back(text);
                }
            }
            if (t.Done() || budget.Exceeded()) return;
            ScanWalk(child, depth + 1, budget, t);
            if (t.Done() || budget.Exceeded()) return;
            Elem next;
            if (FAILED(walker_->GetNextSiblingElementBuildCache(child.get(), cache_.get(), next.put()))) return;
            child = next;
        }
    }

    void CollectNames(const Elem& parent, int depth, int maxDepth, std::vector<std::wstring>& out) {
        Elem child;
        if (FAILED(walker_->GetFirstChildElementBuildCache(parent.get(), cache_.get(), child.put())) || !child) return;
        while (child) {
            BSTR b = nullptr;
            if (SUCCEEDED(child->get_CachedName(&b))) out.push_back(ToLower(Trim(TakeBstr(b))));
            if (depth < maxDepth) CollectNames(child, depth + 1, maxDepth, out);
            Elem next;
            if (FAILED(walker_->GetNextSiblingElementBuildCache(child.get(), cache_.get(), next.put()))) return;
            child = next;
        }
    }

    static const wchar_t* TypeName(CONTROLTYPEID t) {
        static const wchar_t* const kNames[] = {L"Button", L"Calendar", L"CheckBox", L"ComboBox", L"Edit", L"Hyperlink",
                                                L"Image", L"ListItem", L"List", L"Menu", L"MenuBar", L"MenuItem",
                                                L"ProgressBar", L"RadioButton", L"ScrollBar", L"Slider", L"Spinner",
                                                L"StatusBar", L"Tab", L"TabItem", L"Text", L"ToolBar", L"ToolTip",
                                                L"Tree", L"TreeItem", L"Custom", L"Group", L"Thumb", L"DataGrid",
                                                L"DataItem", L"Document", L"SplitButton", L"Window", L"Pane",
                                                L"Header", L"HeaderItem", L"Table", L"TitleBar", L"Separator"};
        int i = t - 50000;
        return (i >= 0 && i < static_cast<int>(sizeof(kNames) / sizeof(kNames[0]))) ? kNames[i] : L"?";
    }

    void DumpWalk(const Elem& parent, int depth, Budget& budget, std::wstring& out) {
        if (depth > 40 || budget.Exceeded()) return;
        Elem child;
        if (FAILED(walker_->GetFirstChildElementBuildCache(parent.get(), cache_.get(), child.put())) || !child) return;
        while (child) {
            ++budget.nodes;
            CONTROLTYPEID type = 0;
            child->get_CachedControlType(&type);
            BSTR n = nullptr, c = nullptr;
            child->get_CachedName(&n);
            child->get_CachedClassName(&c);
            out += std::wstring(static_cast<size_t>(depth) * 2, L' ') + L"[" + TypeName(type) + L"] \"" + TakeBstr(n) +
                   L"\"  class=" + TakeBstr(c) + L"\r\n";
            DumpWalk(child, depth + 1, budget, out);
            if (budget.Exceeded()) return;
            Elem next;
            if (FAILED(walker_->GetNextSiblingElementBuildCache(child.get(), cache_.get(), next.put()))) return;
            child = next;
        }
    }

    HRESULT lastError_ = S_OK;
    winrt::com_ptr<IUIAutomation> uia_;
    winrt::com_ptr<IUIAutomationTreeWalker> walker_;
    winrt::com_ptr<IUIAutomationCacheRequest> cache_;
};

// Clicks the seek bar at the place that corresponds to `target` seconds (moves the mouse pointer
// for a moment and puts it back).
bool ClickSeekBar(const Elem& seek, double target, double duration) {
    if (duration <= 0) {
        Log(L"Cannot seek: unknown track duration");
        return false;
    }
    RECT r{};
    if (FAILED(seek->get_CurrentBoundingRectangle(&r))) return false;
    double ratio = target / duration;
    ratio = ratio < 0 ? 0 : (ratio > 1 ? 1 : ratio);
    int x = r.left + static_cast<int>((r.right - r.left) * ratio);
    int y = r.top + (r.bottom - r.top) / 2;
    POINT old{};
    GetCursorPos(&old);
    SetCursorPos(x, y);
    INPUT in[2] = {};
    in[0].type = INPUT_MOUSE;
    in[0].mi.dwFlags = MOUSEEVENTF_LEFTDOWN;
    in[1].type = INPUT_MOUSE;
    in[1].mi.dwFlags = MOUSEEVENTF_LEFTUP;
    SendInput(2, in, sizeof(INPUT));
    Sleep(60);
    SetCursorPos(old.x, old.y);
    Logf(L"Seeked WMP to %d s (bar click)", static_cast<int>(target));
    return true;
}

}  // namespace

WmpDriver::WmpDriver(const Player& player)
    : player_(player), selector_(ReadSelTags, [](const std::wstring& s) { Log(s); }) {
    seekNames_ = ConfigNames("seek_names", {L"Szukaj", L"Seek"});
    posNames_ = ConfigNames("pos_names", {L"Pozycja bieżąca", L"Current position"});
    pauseNames_ = ConfigNames("pause_names", {L"wstrzymaj", L"pause"});  // button shown while WMP is PLAYING
    playNames_ = ConfigNames("play_names", {L"odtwórz", L"play"});      // button shown while WMP is paused
    thread_ = std::thread([this] { UiThread(); });
}

WmpDriver::~WmpDriver() {
    stop_ = true;
    if (thread_.joinable()) thread_.join();
}

void WmpDriver::Seek(double seconds) {
    std::lock_guard<std::mutex> lock(mutex_);
    pendingSeek_ = seconds < 0 ? 0 : seconds;
}

WmpDriver::Snapshot WmpDriver::GetSnapshot() {
    std::lock_guard<std::mutex> lock(mutex_);
    return snapshot_;
}

void WmpDriver::UiThread() {
    HRESULT co = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    {
        Uia uia;
        if (!uia.Init()) {
            Log(L"UI Automation is not available.");
        } else {
            std::vector<std::wstring> seekLower, posLower;
            for (const auto& n : seekNames_) seekLower.push_back(ToLower(Trim(n)));
            for (const auto& n : posNames_) posLower.push_back(ToLower(Trim(n)));

            HWND hwnd = nullptr;
            Elem win, seek, posbox, meta, group;
            std::vector<std::wstring> texts;
            std::wstring lastFound;
            int fruitless = 0;  // walks in a row that found nothing new
            auto lastWalk = std::chrono::steady_clock::now() - std::chrono::hours(1);
            while (!stop_) {
                Snapshot st;
                try {
                    HWND h = FindWmpWindow();
                    if (h != hwnd) {  // the window changed (or WMP was closed / opened)
                        hwnd = h;
                        win = seek = posbox = meta = group = nullptr;
                        texts.clear();
                        fruitless = 0;
                        lastWalk = std::chrono::steady_clock::now() - std::chrono::hours(1);
                        if (h) {
                            win = uia.Window(h);
                            Logf(L"WMP window %p found", static_cast<void*>(h));
                        }
                    }
                    if (win) {
                        // look for what is still missing: one bounded walk of the control view
                        const bool collect = !meta && wantTexts_;
                        const bool missing = !seek || !posbox || !meta || !group;
                        const bool missingCore = !seek || !posbox || !group;
                        auto now = std::chrono::steady_clock::now();
                        double since = std::chrono::duration<double>(now - lastWalk).count();
                        double interval = missingCore ? (fruitless < 3 ? kLocateEvery : kLocateSlow)
                                                      : (collect ? kLocateEvery : kLocateSlow * 2);
                        if ((missing || collect) && since > interval) {
                            lastWalk = now;
                            Uia::Targets t;
                            t.seekNames = seekLower;
                            t.posNames = posLower;
                            t.needSeek = !seek;
                            t.needPos = !posbox;
                            t.needMeta = !meta;
                            t.needGroup = !group;
                            t.collectTexts = collect;
                            uia.Scan(win, t);
                            if (t.seek) seek = t.seek;
                            if (t.posbox) posbox = t.posbox;
                            if (t.meta) meta = t.meta;
                            if (t.group) group = t.group;
                            if (collect) texts = t.texts;
                            fruitless = t.FoundSomething() ? 0 : fruitless + 1;
                        }

                        bool ok = false;
                        if (seek) {
                            st.position = ParseSeconds(uia.Value(seek, ok));
                            if (!ok) {  // the slider is gone (WMP hides or rebuilds its bottom bar): look for it again
                                Logf(L"WMP UI: the seek slider stopped answering (0x%08X)%s", static_cast<unsigned>(uia.LastError()),
                                     IsIconic(hwnd) ? L"; the WMP window is minimized" : L"");
                                seek = nullptr;
                                fruitless = 0;
                            }
                        }
                        if (st.position < 0 && posbox) {
                            st.position = ParseSeconds(uia.Value(posbox, ok));
                            if (!ok) {
                                posbox = nullptr;
                                fruitless = 0;
                            }
                        }
                        if (meta) {
                            st.metadata = uia.Value(meta, ok);
                            if (!ok) {
                                meta = nullptr;
                                fruitless = 0;
                            }
                        }
                        if (meta) texts.clear();
                        st.texts = texts;
                        if (group) {
                            auto names = uia.ChildNames(group);
                            bool pausable = false, playable = false;
                            for (const auto& n : names) {
                                pausable = pausable || InList(pauseNames_, n);
                                playable = playable || InList(playNames_, n);
                            }
                            if (pausable) { st.playKnown = true; st.playing = true; }
                            else if (playable) { st.playKnown = true; st.playing = false; }
                            else if (names.empty()) {  // the group has no children any more: it is a stale element
                                group = nullptr;
                                fruitless = 0;
                            }
                        }
                        {   // what was found, logged whenever it changes (this is what to look at if WMP is not followed)
                            std::wstring found = std::wstring(L"seek slider ") + (seek ? L"yes" : L"NO") + L", position box " +
                                (posbox ? L"yes" : L"NO") + L", metadata box " + (meta ? L"yes" : L"no") +
                                L", transport group " + (group ? L"yes" : L"NO") + L", play state " +
                                (st.playKnown ? (st.playing ? L"playing" : L"paused") : L"unknown") +
                                (IsIconic(hwnd) ? L", window minimized" : L"");
                            if (found != lastFound) {
                                lastFound = found;
                                Logf(L"WMP UI: %s", found.c_str());
                            }
                        }
                        double target = -1;
                        {
                            std::lock_guard<std::mutex> lock(mutex_);
                            target = pendingSeek_;
                            pendingSeek_ = -1;
                        }
                        if (target >= 0 && seek) {
                            ClickSeekBar(seek, target, duration_);
                            bool ok2 = false;
                            double p = ParseSeconds(uia.Value(seek, ok2));
                            if (ok2 && p >= 0) st.position = p;
                        }
                    }
                } catch (...) {
                    win = seek = posbox = meta = group = nullptr;
                    hwnd = nullptr;
                }
                {
                    std::lock_guard<std::mutex> lock(mutex_);
                    snapshot_ = st;
                }
                for (int i = 0; i < 5 && !stop_; ++i) Sleep(100);
            }
        }
    }
    if (SUCCEEDED(co)) CoUninitialize();
}

PlayerState WmpDriver::Poll() {
    PlayerState s;
    std::vector<DWORD> pids = PidsOfExes(player_.exes);
    s.present = !pids.empty();
    if (!s.present) return s;
    Snapshot st = GetSnapshot();
    double now = std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
    std::vector<std::wstring> files = OpenAudioFiles(player_.exes);
    s.file = selector_.Update(files, st.metadata, st.position, now, st.texts);
    wantTexts_ = selector_.Current().empty();  // texts are only needed to identify a track
    s.key = s.file;
    if (files.size() != lastFileCount_) {
        lastFileCount_ = files.size();
        Logf(L"WMP holds %d audio file(s) open; current track %s", static_cast<int>(files.size()),
             s.file.empty() ? L"not identified" : FileName(s.file).c_str());
    }
    s.playKnown = st.playKnown;
    s.playing = st.playing;
    if (!s.playKnown) {  // the transport buttons cannot be read: ask Windows whether WMP is making sound
        AudioState audio = GetAudioState(pids);
        if (audio != AudioState::Unknown) {
            s.playKnown = true;
            s.playing = audio == AudioState::Playing;
        }
    }
    s.stopped = false;
    s.position = st.position;
    return s;
}

void WmpDriver::Command(const std::string& name) {
    HWND h = FindWmpWindow();
    if (!h) return;
    for (const auto& c : kAppCommands)
        if (name == c.first) PostMessageW(h, kWmAppCommand, reinterpret_cast<WPARAM>(h), static_cast<LPARAM>(c.second) << 16);
}

bool DumpWmpUi(const std::wstring& path) {
    struct Result {
        bool ok = false;
        std::wstring text;
    } result;
    std::thread worker([&result] {  // UI Automation is happiest in a multi-threaded apartment
        HRESULT co = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        {
            Uia uia;
            if (uia.Init()) {
                Elem win = uia.Window(FindWmpWindow());
                if (win) {
                    result.text = uia.Dump(win);
                    result.ok = true;
                }
            }
        }
        if (SUCCEEDED(co)) CoUninitialize();
    });
    worker.join();
    if (!result.ok) return false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::string utf8 = "\xEF\xBB\xBF" + WideToUtf8(result.text);
    DWORD w = 0;
    WriteFile(h, utf8.data(), static_cast<DWORD>(utf8.size()), &w, nullptr);
    CloseHandle(h);
    return true;
}

}  // namespace wmpb
