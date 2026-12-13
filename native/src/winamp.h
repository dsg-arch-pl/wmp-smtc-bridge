// Winamp / WACUP driver: state, position, exact seeking and the playing file, all through the
// documented message API (wa_ipc.h). No UI Automation, no mouse clicks.
#pragma once
#include <mutex>
#include <string>
#include <unordered_map>

#include "driver.h"

namespace wmpb {

class WinampDriver : public IPlayerDriver {
public:
    explicit WinampDriver(const Player& player);
    ~WinampDriver() override;
    WinampDriver(const WinampDriver&) = delete;
    WinampDriver& operator=(const WinampDriver&) = delete;

    PlayerState Poll() override;
    void Command(const std::string& name) override;   // "play" | "pause" | "next" | "previous"
    void Seek(double seconds) override;
    std::wstring ExePath() override;                  // of the running player, "" if not running
    bool CanSeek() const override { return true; }

private:
    HWND Locate();                           // the main window of THIS player (not of its twin)
    void Bind(HWND hwnd);
    void Unbind();
    bool Send(UINT ipc, WPARAM wparam, LONG_PTR& result);
    std::wstring ReadString(ULONG_PTR address, bool wide);
    bool IsFile(const std::wstring& path);

    const Player& player_;
    std::mutex mutex_;
    HWND hwnd_ = nullptr;
    HANDLE process_ = nullptr;
    bool wow64_ = true;
    unsigned version_ = 0;
    std::unordered_map<std::wstring, bool> existsCache_;
};

}  // namespace wmpb
