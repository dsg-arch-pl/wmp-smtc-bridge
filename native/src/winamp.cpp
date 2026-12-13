#include "winamp.h"

#include <vector>

namespace wmpb {

namespace {
constexpr UINT IPC_GETVERSION = 0;
constexpr UINT IPC_ISPLAYING = 104;        // 1 = playing, 3 = paused, 0 = stopped
constexpr UINT IPC_GETOUTPUTTIME = 105;    // wParam 0 = position (ms), 1 = length (s); -1 = unknown
constexpr UINT IPC_JUMPTOTIME = 106;       // wParam = ms
constexpr UINT IPC_GETLISTPOS = 125;
constexpr UINT IPC_GETPLAYLISTFILE = 211;
constexpr UINT IPC_GETPLAYLISTTITLE = 212;
constexpr UINT IPC_GETPLAYLISTFILEW = 214; // Winamp 5.x (Unicode)
constexpr WPARAM CMD_PREV = 40044, CMD_PLAY = 40045, CMD_PAUSE = 40046, CMD_NEXT = 40048;

std::wstring ImageName(HANDLE process) {
    wchar_t buf[1024];
    DWORD size = 1024;
    if (!QueryFullProcessImageNameW(process, 0, buf, &size)) return std::wstring();
    return FileName(buf);
}
}  // namespace

WinampDriver::WinampDriver(const Player& player) : player_(player) {}

WinampDriver::~WinampDriver() { Unbind(); }

HWND WinampDriver::Locate() {
    if (hwnd_ && IsWindow(hwnd_)) return hwnd_;
    HWND found = nullptr;
    HWND h = nullptr;
    // Winamp, WACUP and other Winamp-compatible players share one window class:
    // pick the window whose process is THIS player's executable.
    while ((h = FindWindowExW(nullptr, h, player_.windowClass.c_str(), nullptr)) != nullptr) {
        DWORD pid = 0;
        GetWindowThreadProcessId(h, &pid);
        HANDLE p = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
        if (!p) continue;
        bool mine = MatchesExe(player_, ToLower(ImageName(p)));
        CloseHandle(p);
        if (mine) {
            found = h;
            break;
        }
    }
    if (found != hwnd_) {
        Unbind();
        if (found) Bind(found);
    }
    return hwnd_;
}

void WinampDriver::Bind(HWND hwnd) {
    hwnd_ = hwnd;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    process_ = OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    BOOL wow = TRUE;
    if (process_ && IsWow64Process(process_, &wow)) wow64_ = wow != FALSE;
    LONG_PTR v = 0;
    version_ = Send(IPC_GETVERSION, 0, v) && v > 0 ? static_cast<unsigned>(v) : 0;
    Logf(L"Bound to window %p, version 0x%X, 32-bit process: %d", static_cast<void*>(hwnd), version_, wow64_ ? 1 : 0);
}

void WinampDriver::Unbind() {
    if (process_) CloseHandle(process_);
    process_ = nullptr;
    hwnd_ = nullptr;
}

bool WinampDriver::Send(UINT ipc, WPARAM wparam, LONG_PTR& result) {
    if (!hwnd_) return false;
    DWORD_PTR res = 0;
    LRESULT ok = SendMessageTimeoutW(hwnd_, WM_USER, wparam, static_cast<LPARAM>(ipc), SMTO_ABORTIFHUNG, 500, &res);
    if (!ok) return false;
    result = static_cast<LONG_PTR>(res);
    if (static_cast<unsigned long long>(res) == 0xFFFFFFFFull) result = -1;  // 32-bit -1, zero-extended
    return true;
}

// Reads a NUL-terminated string from the player's memory. The block is read in small aligned
// pieces so a read never crosses into an unmapped page.
std::wstring WinampDriver::ReadString(ULONG_PTR address, bool wide) {
    if (!process_ || address == 0) return std::wstring();
    if (wow64_) address &= 0xFFFFFFFFull;
    constexpr SIZE_T kStep = 128;
    std::vector<unsigned char> data;
    while (data.size() < 4096) {
        SIZE_T n = kStep - (address % kStep);
        unsigned char buf[kStep];
        SIZE_T got = 0;
        if (!ReadProcessMemory(process_, reinterpret_cast<LPCVOID>(address), buf, n, &got) || got == 0) break;
        data.insert(data.end(), buf, buf + got);
        address += got;
        if (wide) {
            for (size_t i = 0; i + 1 < data.size(); i += 2) {
                if (data[i] == 0 && data[i + 1] == 0)
                    return std::wstring(reinterpret_cast<const wchar_t*>(data.data()), i / 2);
            }
        } else {
            for (size_t i = 0; i < data.size(); ++i) {
                if (data[i] == 0) {
                    if (i == 0) return std::wstring();
                    int len = MultiByteToWideChar(CP_ACP, 0, reinterpret_cast<const char*>(data.data()),
                                                  static_cast<int>(i), nullptr, 0);
                    std::wstring w(static_cast<size_t>(len), L'\0');
                    if (len > 0)
                        MultiByteToWideChar(CP_ACP, 0, reinterpret_cast<const char*>(data.data()),
                                            static_cast<int>(i), &w[0], len);
                    return w;
                }
            }
        }
    }
    return std::wstring();
}

bool WinampDriver::IsFile(const std::wstring& path) {
    auto it = existsCache_.find(path);
    if (it != existsCache_.end()) return it->second;
    if (existsCache_.size() > 500) existsCache_.clear();
    DWORD a = GetFileAttributesW(path.c_str());
    bool ok = a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
    existsCache_[path] = ok;
    return ok;
}

PlayerState WinampDriver::Poll() {
    std::lock_guard<std::mutex> lock(mutex_);
    PlayerState s;
    if (!Locate()) return s;
    s.present = true;

    LONG_PTR status = 0;
    if (!Send(IPC_ISPLAYING, 0, status)) {  // Winamp is busy: keep the previous state
        s.busy = true;
        return s;
    }
    LONG_PTR posMs = -1, lenSec = -1, idx = 0;
    Send(IPC_GETOUTPUTTIME, 0, posMs);
    Send(IPC_GETOUTPUTTIME, 1, lenSec);
    Send(IPC_GETLISTPOS, 0, idx);

    std::wstring path;
    LONG_PTR addr = 0;
    if (version_ >= 0x5000 && Send(IPC_GETPLAYLISTFILEW, static_cast<WPARAM>(idx), addr) && addr > 0)
        path = ReadString(static_cast<ULONG_PTR>(addr), true);
    if (path.empty() && Send(IPC_GETPLAYLISTFILE, static_cast<WPARAM>(idx), addr) && addr > 0)
        path = ReadString(static_cast<ULONG_PTR>(addr), false);
    std::wstring title;
    if (Send(IPC_GETPLAYLISTTITLE, static_cast<WPARAM>(idx), addr) && addr > 0)
        title = ReadString(static_cast<ULONG_PTR>(addr), false);

    if (!path.empty() && IsFile(path) && IsAudioExtension(FileExt(path))) s.file = path;
    s.title = title;
    s.key = !path.empty() ? path : title;
    s.playing = status == 1;
    s.stopped = status == 0;
    s.position = posMs >= 0 ? static_cast<double>(posMs) / 1000.0 : -1;
    s.duration = lenSec > 0 ? static_cast<double>(lenSec) : -1;
    return s;
}

void WinampDriver::Command(const std::string& name) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!Locate()) return;
    LONG_PTR status = 0;
    Send(IPC_ISPLAYING, 0, status);
    WPARAM cmd = 0;
    if (name == "next") {
        cmd = CMD_NEXT;
    } else if (name == "previous") {
        cmd = CMD_PREV;
    } else if (name == "play") {
        // Winamp's Play restarts the track; resuming from pause is the (toggling) Pause command
        cmd = status == 3 ? CMD_PAUSE : (status == 0 ? CMD_PLAY : 0);
    } else if (name == "pause") {
        cmd = status == 1 ? CMD_PAUSE : 0;
    }
    if (cmd) PostMessageW(hwnd_, WM_COMMAND, cmd, 0);
}

void WinampDriver::Seek(double seconds) {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!Locate()) return;
    LONG_PTR r = 0;
    Send(IPC_JUMPTOTIME, static_cast<WPARAM>(seconds < 0 ? 0 : seconds * 1000.0), r);
}

std::wstring WinampDriver::ExePath() {
    std::lock_guard<std::mutex> lock(mutex_);
    if (!Locate() || !process_) return std::wstring();
    wchar_t buf[1024];
    DWORD size = 1024;
    return QueryFullProcessImageNameW(process_, 0, buf, &size) ? std::wstring(buf) : std::wstring();
}

}  // namespace wmpb
