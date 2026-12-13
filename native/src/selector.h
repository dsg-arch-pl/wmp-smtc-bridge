// Works out which file a player is really playing (pure logic, no Windows calls).
//
// A player keeps handles open to many files (old ones, the queue, prefetch), so the open files
// are only CANDIDATES. The decision comes from the text the player displays:
//   * no current track: collect the texts seen during the last ~20 s and pick the file whose
//     title unambiguously explains them; with a single open file, take it;
//   * current track set: change it only when the displayed TITLE matches exactly one other file
//     and does not match the current one at all (2 polls in a row);
//   * the current file vanished from the handles (3 polls) or the position is beyond its length:
//     start identifying from scratch.
#pragma once
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace wmpb {

struct SelTags {
    std::wstring title, artist, album;
    double duration = 0;
};

class TrackSelector {
public:
    using TagReader = std::function<SelTags(const std::wstring& path)>;
    using Logger = std::function<void(const std::wstring&)>;

    explicit TrackSelector(TagReader reader, Logger logger = nullptr);

    // files: candidates; meta: the player's main text ("" if none); pos: seconds or -1;
    // now: any monotonic clock in seconds; extra: further texts seen in the player window.
    // Returns the chosen file or "" when the track is not known (yet).
    std::wstring Update(const std::vector<std::wstring>& files, const std::wstring& meta, double pos, double now,
                        const std::vector<std::wstring>& extra = {});

    const std::wstring& Reason() const { return reason_; }
    const std::wstring& Current() const { return current_; }

    static constexpr double kObsTtl = 20.0;   // seconds observed texts are remembered
    static constexpr int kConfirm = 2;        // consecutive polls confirming a track change
    static constexpr int kLostPolls = 3;      // polls without the file before it counts as lost
    static constexpr size_t kSmallSet = 5;    // with this many open files or fewer, "newest handle" is allowed
    static constexpr int kSmallWait = 10;     // ...but only after this many polls without identification

private:
    static std::wstring N(const std::wstring& s);
    const SelTags& Tags(const std::wstring& f);
    int Weight(const std::wstring& f, const std::wstring& o);
    std::wstring Identify(const std::vector<std::wstring>& files, double now);
    std::wstring Switch(const std::wstring& f, const std::wstring& why);

    TagReader reader_;
    Logger logger_;
    std::map<std::wstring, SelTags> cache_;
    std::map<std::wstring, double> firstSeen_;
    std::map<std::wstring, double> obs_;
    std::wstring current_, reason_, cand_;
    double prevPos_ = -1;
    int missing_ = 0, candN_ = 0, unidPolls_ = 0;
    double lastReport_ = -1e9;
};

}  // namespace wmpb
