// Windows Media Player (legacy wmplayer.exe) driver.
//   * position, play/pause and the now-playing text: UI Automation of the WMP window, read by a
//     background thread (UIA calls are slow and cross-process);
//   * the playing file: files open in wmplayer.exe, matched by the displayed text (TrackSelector);
//     in views without the "metadata" box (Now Playing) the visible texts of the window are used;
//   * buttons: WM_APPCOMMAND posted to the WMP window;
//   * seeking: WMP rejects value changes on its seek slider, so a click on the bar is used.
// The UI element names are those of the Polish WMP; for other languages see config.json
// (seek_names, pos_names, pause_names, play_names).
#pragma once
#include <atomic>
#include <chrono>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "driver.h"
#include "selector.h"

namespace wmpb {

// Writes the UI Automation tree of the WMP window to a text file (--dump-ui). false = WMP window not found.
bool DumpWmpUi(const std::wstring& path);

class WmpDriver : public IPlayerDriver {
public:
    explicit WmpDriver(const Player& player);
    ~WmpDriver() override;

    PlayerState Poll() override;
    void Command(const std::string& name) override;
    void Seek(double seconds) override;
    std::wstring ExePath() override { return std::wstring(); }  // found in the registry by the caller
    bool CanSeek() const override { return true; }
    int Debounce() const override { return 2; }
    bool SmtcFallback() const override { return true; }
    void SetDuration(double seconds) override { duration_ = seconds; }

private:
    struct Snapshot {
        double position = -1;
        bool playKnown = false;
        bool playing = false;
        std::wstring metadata;
        std::vector<std::wstring> texts;
    };

    void UiThread();
    Snapshot GetSnapshot();

    const Player& player_;
    TrackSelector selector_;
    std::mutex mutex_;
    Snapshot snapshot_;
    double pendingSeek_ = -1;
    std::atomic<double> duration_{0};
    std::atomic<bool> stop_{false};
    std::atomic<bool> wantTexts_{true};   // scan the window texts only while the track is unknown
    std::thread thread_;
    std::chrono::steady_clock::time_point start_ = std::chrono::steady_clock::now();

    std::vector<std::wstring> seekNames_, posNames_, pauseNames_, playNames_;
    size_t lastFileCount_ = static_cast<size_t>(-1);
};

}  // namespace wmpb
