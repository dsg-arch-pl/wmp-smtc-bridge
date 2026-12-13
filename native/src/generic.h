// Generic driver for players without a control API (foobar2000, MusicBee, XMPlay, custom players):
//   * what plays: the title of the main window, parsed with the player's title pattern;
//     the audio file is found among the files the process holds open (same selector as WMP),
//     otherwise the title text alone is shown;
//   * play / pause: guessed from the title (paused pattern); without one "a title is shown" = playing;
//   * position: estimated by the bridge; no seeking;
//   * buttons: the player's command line (e.g. foobar2000 /next) or WM_APPCOMMAND.
#pragma once
#include <chrono>
#include <string>
#include <vector>

#include "driver.h"
#include "selector.h"
#include "titles.h"

namespace wmpb {

// Visible, un-owned top-level windows of the player's executables (the main window; dialogs are owned).
struct PlayerWindow {
    HWND hwnd;
    std::wstring title;
    std::wstring exePath;
};
std::vector<PlayerWindow> FindPlayerWindows(const std::vector<std::wstring>& exeNames);

class GenericDriver : public IPlayerDriver {
public:
    explicit GenericDriver(const Player& player);
    PlayerState Poll() override;
    void Command(const std::string& name) override;
    void Seek(double) override {}
    std::wstring ExePath() override;
    bool CanSeek() const override { return false; }
    int Debounce() const override { return 2; }

private:
    const Player& player_;
    TitlePattern regex_, paused_;
    bool hasPaused_ = false;
    TrackSelector selector_;
    HWND hwnd_ = nullptr;
    std::wstring path_;
    std::chrono::steady_clock::time_point start_ = std::chrono::steady_clock::now();
};

}  // namespace wmpb
