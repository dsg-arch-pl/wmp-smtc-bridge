#include "wmp.h"

#include <unknwn.h>

#include <UIAutomation.h>
#include <oleauto.h>

#include <winrt/base.h>

#include "media.h"
#include "openfiles.h"

namespace wmpb {

namespace {

constexpr UINT kWmAppCommand = 0x0319;
const std::pair<const char*, int> kAppCommands[] = {{"next", 11}, {"previous", 12}, {"play", 14}, {"pause", 14}};
constexpr double kScanEvery = 3.0;   // seconds between text scans (only without the 'metadata' box and only while the track is unknown)
constexpr int kScanDepth = 14;       // limits of one scan: WMP's tree can hold thousands of elements and every
constexpr int kScanNodes = 600;      // UI Automation call is answered by WMP's own UI thread, so a scan must stay short
constexpr double kScanSeconds = 0.4;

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
using Cond = winrt::com_ptr<IUIAutomationCondition>;

std::wstring TakeBstr(BSTR b) {
    std::wstring s = b ? std::wstring(b, SysStringLen(b)) : std::wstring();
    SysFreeString(b);
    return s;
}

// The UI Automation part: one instance lives in the UI thread.
class Uia {
public:
    bool Init() {
        if (FAILED(CoCreateInstance(__uuidof(CUIAutomation), nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(uia_.put()))))
            return false;
        if (FAILED(uia_->CreateTrueCondition(true_.put()))) return false;
        if (FAILED(uia_->CreateCacheRequest(cacheName_.put()))) return false;
        if (FAILED(uia_->get_ControlViewWalker(walker_.put()))) return false;
        cacheName_->AddProperty(UIA_NamePropertyId);
        cacheName_->AddProperty(UIA_ControlTypePropertyId);
        cacheName_->AddProperty(UIA_ClassNamePropertyId);
        return true;
    }

    Elem Window() {
        HWND h = FindWindowW(L"WMPlayerApp", nullptr);
        if (!h) return nullptr;
        Elem e;
        if (FAILED(uia_->ElementFromHandle(h, e.put()))) return nullptr;
        return e;
    }

    Cond TypeAndName(CONTROLTYPEID type, const std::wstring& name) {
        Cond byType, byName, both;
        VARIANT vt;
        VariantInit(&vt);
        vt.vt = VT_I4;
        vt.lVal = type;
        if (FAILED(uia_->CreatePropertyCondition(UIA_ControlTypePropertyId, vt, byType.put()))) return nullptr;
        VARIANT vn;
        VariantInit(&vn);
        vn.vt = VT_BSTR;
        vn.bstrVal = SysAllocString(name.c_str());
        HRESULT hr = uia_->CreatePropertyCondition(UIA_NamePropertyId, vn, byName.put());
        VariantClear(&vn);
        if (FAILED(hr)) return nullptr;
        if (FAILED(uia_->CreateAndCondition(byType.get(), byName.get(), both.put()))) return nullptr;
        return both;
    }

    Elem Find(const Elem& root, CONTROLTYPEID type, const std::vector<std::wstring>& names) {
        for (const auto& n : names) {
            Cond c = TypeAndName(type, n);
            if (!c) continue;
            Elem e;
            if (SUCCEEDED(root->FindFirst(TreeScope_Descendants, c.get(), e.put())) && e) return e;
        }
        return nullptr;
    }

    // Value of an element with the Value pattern ("" on failure, ok = false).
    std::wstring Value(const Elem& e, bool& ok) {
        ok = false;
        winrt::com_ptr<IUnknown> unk;
        if (FAILED(e->GetCurrentPattern(UIA_ValuePatternId, unk.put())) || !unk) return std::wstring();
        auto vp = unk.try_as<IUIAutomationValuePattern>();
        if (!vp) return std::wstring();
        BSTR b = nullptr;
        if (FAILED(vp->get_CurrentValue(&b))) return std::wstring();
        ok = true;
        return TakeBstr(b);
    }

    // Texts of the window (playlist items, headings...): a bounded depth-first walk of the control
    // view, never more than kScanNodes elements / kScanSeconds, so WMP is not slowed down.
    std::vector<std::wstring> TextsBelow(const Elem& root) {
        std::vector<std::wstring> out;
        if (!walker_) return out;
        Budget budget;
        budget.start = std::chrono::steady_clock::now();
        Walk(root, 0, budget, out);
        return out;
    }

        // The whole tree as text (for --dump-ui): "[Slider] "Szukaj"  class=..." with indentation.
    std::wstring Dump(const Elem& root) {
        std::wstring out;
        if (!walker_) return out;
        Budget budget;
        budget.start = std::chrono::steady_clock::now();
        budget.maxNodes = 5000;
        budget.maxSeconds = 20.0;
        DumpWalk(root, 0, budget, out);
        if (budget.Exceeded()) out += L"... (stopped: node or time limit reached)\r\n";
        return out;
    }

    // Lower-case names of the transport buttons (Play / Pause ...).
    std::vector<std::wstring> ChildNames(const Elem& group) {
        std::vector<std::wstring> out;
        winrt::com_ptr<IUIAutomationElementArray> arr;
        if (FAILED(group->FindAllBuildCache(TreeScope_Children, true_.get(), cacheName_.get(), arr.put())) || !arr) return out;
        int n = 0;
        arr->get_Length(&n);
        for (int i = 0; i < n; ++i) {
            Elem e;
            BSTR b = nullptr;
            if (SUCCEEDED(arr->GetElement(i, e.put())) && SUCCEEDED(e->get_CachedName(&b))) out.push_back(ToLower(TakeBstr(b)));
        }
        return out;
    }

    Elem FindGroup(const Elem& root, const wchar_t* name) {
        Cond c = TypeAndName(UIA_GroupControlTypeId, name);
        if (!c) return nullptr;
        Elem e;
        if (SUCCEEDED(root->FindFirst(TreeScope_Descendants, c.get(), e.put())) && e) return e;
        return nullptr;
    }

private:
    struct Budget {
        std::chrono::steady_clock::time_point start;
        int nodes = 0;
        int maxNodes = kScanNodes;
        double maxSeconds = kScanSeconds;
        bool Exceeded() const {
            return nodes >= maxNodes ||
                   std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() > maxSeconds;
        }
    };

    static bool IsTextType(CONTROLTYPEID t) {
        return t == UIA_TextControlTypeId || t == UIA_ListItemControlTypeId || t == UIA_DataItemControlTypeId ||
               t == UIA_EditControlTypeId || t == UIA_HyperlinkControlTypeId;
    }

    void Walk(const Elem& parent, int depth, Budget& budget, std::vector<std::wstring>& out) {
        if (depth > kScanDepth || out.size() >= 80 || budget.Exceeded()) return;
        Elem child;
        if (FAILED(walker_->GetFirstChildElementBuildCache(parent.get(), cacheName_.get(), child.put())) || !child) return;
        while (child) {
            ++budget.nodes;
            CONTROLTYPEID type = 0;
            if (SUCCEEDED(child->get_CachedControlType(&type)) && IsTextType(type)) {
                BSTR b = nullptr;
                if (SUCCEEDED(child->get_CachedName(&b))) {
                    std::wstring name = Trim(TakeBstr(b));
                    if (!name.empty() && name.size() < 200) {
                        bool dup = false;
                        for (const auto& x : out) dup = dup || x == name;
                        if (!dup) out.push_back(name);
                    }
                }
            }
            if (out.size() >= 80 || budget.Exceeded()) return;
            Walk(child, depth + 1, budget, out);
            if (budget.Exceeded()) return;
            Elem next;
            if (FAILED(walker_->GetNextSiblingElementBuildCache(child.get(), cacheName_.get(), next.put()))) return;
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
        if (FAILED(walker_->GetFirstChildElementBuildCache(parent.get(), cacheName_.get(), child.put())) || !child) return;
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
            if (FAILED(walker_->GetNextSiblingElementBuildCache(child.get(), cacheName_.get(), next.put()))) return;
            child = next;
        }
    }

    winrt::com_ptr<IUIAutomation> uia_;
    winrt::com_ptr<IUIAutomationTreeWalker> walker_;
    Cond true_;
    winrt::com_ptr<IUIAutomationCacheRequest> cacheName_;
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
            Elem win, seek, posbox, meta, group;
            std::vector<std::wstring> texts;
            std::wstring lastFound;
            auto lastScan = std::chrono::steady_clock::now() - std::chrono::hours(1);
            while (!stop_) {
                Snapshot st;
                try {
                    if (!win) {
                        win = uia.Window();
                    } else {
                        HWND h = FindWindowW(L"WMPlayerApp", nullptr);
                        if (!h) win = seek = posbox = meta = group = nullptr;
                    }
                    if (win) {
                        if (!seek) seek = uia.Find(win, UIA_SliderControlTypeId, seekNames_);
                        if (!posbox) posbox = uia.Find(win, UIA_EditControlTypeId, posNames_);
                        if (!meta) meta = uia.Find(win, UIA_EditControlTypeId, {L"metadata"});
                        if (!group) group = uia.FindGroup(win, L"TransportButtongroup");

                        bool ok = false;
                        if (seek) {
                            st.position = ParseSeconds(uia.Value(seek, ok));
                            if (!ok) seek = nullptr;
                        }
                        if (st.position < 0 && posbox) {
                            st.position = ParseSeconds(uia.Value(posbox, ok));
                            if (!ok) posbox = nullptr;
                        }
                        if (meta) {
                            st.metadata = uia.Value(meta, ok);
                            if (!ok) meta = nullptr;
                        }
                        // views without the 'metadata' box (Now Playing): collect the visible texts so
                        // the track can still be identified
                        if (!meta) {
                            auto now = std::chrono::steady_clock::now();
                            if (wantTexts_ && std::chrono::duration<double>(now - lastScan).count() > kScanEvery) {
                                lastScan = now;
                                texts = uia.TextsBelow(win);
                            }
                        } else {
                            texts.clear();
                        }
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
                        }
                        {   // what was found, logged whenever it changes (this is what to look at if WMP is not followed)
                            std::wstring found = std::wstring(L"seek slider ") + (seek ? L"yes" : L"NO") + L", position box " +
                                (posbox ? L"yes" : L"no") + L", metadata box " + (meta ? L"yes" : L"no") +
                                L", transport group " + (group ? L"yes" : L"NO") + L", play state " +
                                (st.playKnown ? (st.playing ? L"playing" : L"paused") : L"unknown");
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
    s.present = !PidsOfExes(player_.exes).empty();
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
    s.stopped = false;
    s.position = st.position;
    return s;
}

void WmpDriver::Command(const std::string& name) {
    HWND h = FindWindowW(L"WMPlayerApp", nullptr);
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
                Elem win = uia.Window();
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
