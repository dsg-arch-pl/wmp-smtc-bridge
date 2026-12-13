#include "selector.h"

#include <algorithm>

#include "util.h"

namespace wmpb {

TrackSelector::TrackSelector(TagReader reader, Logger logger) : reader_(std::move(reader)), logger_(std::move(logger)) {}

std::wstring TrackSelector::N(const std::wstring& s) { return ToLower(Trim(s)); }

const SelTags& TrackSelector::Tags(const std::wstring& f) {
    auto it = cache_.find(f);
    if (it == cache_.end()) {
        if (cache_.size() > 512) cache_.clear();
        it = cache_.emplace(f, reader_ ? reader_(f) : SelTags()).first;
    }
    return it->second;
}

// 3 = the text is the file's title, 1 = artist or album, 0 = no match
int TrackSelector::Weight(const std::wstring& f, const std::wstring& o) {
    const SelTags& t = Tags(f);
    if (o == N(t.title) || o == N(FileStem(f)) || o == N(t.artist + L" - " + t.title)) return 3;
    if (o == N(t.album) || o == N(t.artist)) return 1;
    return 0;
}

std::wstring TrackSelector::Identify(const std::vector<std::wstring>& files, double now) {
    for (auto it = obs_.begin(); it != obs_.end();) {
        if (now - it->second > kObsTtl) it = obs_.erase(it);
        else ++it;
    }
    if (obs_.empty()) return std::wstring();
    std::vector<std::pair<int, std::wstring>> scores;
    for (const auto& f : files) {
        int sum = 0;
        for (const auto& kv : obs_) sum += Weight(f, kv.first);
        scores.emplace_back(sum, f);
    }
    std::stable_sort(scores.begin(), scores.end(),
                     [](const std::pair<int, std::wstring>& a, const std::pair<int, std::wstring>& b) { return a.first > b.first; });
    if (scores.empty() || scores[0].first < 3) return std::wstring();                  // no title matches
    if (scores.size() > 1 && scores[1].first == scores[0].first) return std::wstring();  // ambiguous
    return scores[0].second;
}

std::wstring TrackSelector::Switch(const std::wstring& f, const std::wstring& why) {
    Tags(f);  // make sure there is a cache entry
    current_ = f;
    reason_ = why;
    cand_.clear();
    candN_ = 0;
    unidPolls_ = 0;
    missing_ = 0;
    return f;
}

std::wstring TrackSelector::Update(const std::vector<std::wstring>& files, const std::wstring& meta, double pos,
                                   double now, const std::vector<std::wstring>& extra) {
    const std::wstring m = N(meta);
    if (!m.empty()) obs_[m] = now;
    for (const auto& t : extra) {
        std::wstring n = N(t);
        if (!n.empty()) obs_[n] = now;
    }

    // position reset = new track (or restart): forget old observations
    if (pos >= 0 && prevPos_ >= 0 && pos < 5 && prevPos_ > pos + 3) {
        obs_.clear();
        if (!m.empty()) obs_[m] = now;
        for (const auto& t : extra) {
            std::wstring n = N(t);
            if (!n.empty()) obs_[n] = now;
        }
    }
    if (pos >= 0) prevPos_ = pos;

    auto contains = [&files](const std::wstring& f) { return std::find(files.begin(), files.end(), f) != files.end(); };
    for (auto it = firstSeen_.begin(); it != firstSeen_.end();) {
        if (!contains(it->first)) it = firstSeen_.erase(it);
        else ++it;
    }
    for (const auto& f : files) firstSeen_.emplace(f, now);

    if (files.empty()) {
        if (++missing_ >= kLostPolls) current_.clear();
        return current_;
    }

    std::wstring cur = current_;
    if (!cur.empty() && !contains(cur)) {
        if (++missing_ < kLostPolls) return cur;  // handle briefly missing
        cur.clear();
        current_.clear();
    } else if (!cur.empty()) {
        missing_ = 0;
        double dur = Tags(cur).duration;
        if (pos >= 0 && dur > 0 && pos > dur + 2) {  // impossible: position greater than the length
            cur.clear();
            current_.clear();
        }
    }

    // --- no current track: identify it ---
    if (cur.empty()) {
        std::wstring cand = Identify(files, now);
        if (!cand.empty()) return Switch(cand, L"title from UI");
        if (files.size() == 1) return Switch(files[0], L"only open file");
        ++unidPolls_;
        if (files.size() <= kSmallSet && unidPolls_ >= kSmallWait) {
            const std::wstring* newest = &files[0];
            for (const auto& f : files)
                if (firstSeen_[f] > firstSeen_[*newest]) newest = &f;
            return Switch(*newest, L"newest handle (few files)");
        }
        if (!obs_.empty() && now - lastReport_ > 30) {
            lastReport_ = now;
            if (logger_) {
                std::wstring seen;
                for (const auto& kv : obs_) seen += (seen.empty() ? L"" : L" | ") + kv.first;
                logger_(L"Track not identified. Texts seen in the player: " + seen +
                        L"; open files: " + std::to_wstring(files.size()));
            }
        }
        return std::wstring();
    }

    // --- there is a current track: change only on hard evidence ---
    if (!m.empty()) {
        std::vector<std::wstring> hits;
        for (const auto& f : files)
            if (Weight(f, m) == 3) hits.push_back(f);
        if (hits.size() == 1 && hits[0] != cur && Weight(cur, m) == 0) {
            if (hits[0] == cand_) {
                ++candN_;
            } else {
                cand_ = hits[0];
                candN_ = 1;
            }
            if (candN_ >= kConfirm) return Switch(hits[0], L"player shows title '" + m + L"'");
            return cur;
        }
    }
    cand_.clear();
    candN_ = 0;
    return cur;
}

}  // namespace wmpb
