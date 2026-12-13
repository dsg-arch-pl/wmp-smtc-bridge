#include "titles.h"

#include "util.h"

namespace wmpb {

bool TitlePattern::Compile(const std::wstring& pattern, std::wstring* error) {
    valid_ = false;
    names_.clear();
    std::wstring src = pattern;
    auto flags = std::regex_constants::ECMAScript;
    if (src.compare(0, 4, L"(?i)") == 0) {
        flags |= std::regex_constants::icase;
        src.erase(0, 4);
    }

    std::wstring out;
    int group = 0;
    bool inClass = false;
    for (size_t i = 0; i < src.size(); ++i) {
        wchar_t c = src[i];
        if (c == L'\\') {  // escape: copy the pair
            out += c;
            if (i + 1 < src.size()) out += src[++i];
            continue;
        }
        if (inClass) {
            if (c == L']') inClass = false;
            out += c;
            continue;
        }
        if (c == L'[') {
            inClass = true;
            out += c;
            continue;
        }
        if (c != L'(') {
            out += c;
            continue;
        }
        if (i + 1 < src.size() && src[i + 1] == L'?') {
            if (src.compare(i, 4, L"(?P<") == 0) {  // named group -> plain capturing group
                size_t end = src.find(L'>', i + 4);
                if (end == std::wstring::npos) {
                    if (error) *error = L"unterminated group name";
                    return false;
                }
                names_[NarrowAscii(src.substr(i + 4, end - (i + 4)))] = ++group;
                out += L'(';
                i = end;
                continue;
            }
            if (src.compare(i, 3, L"(?:") == 0 || src.compare(i, 3, L"(?=") == 0 || src.compare(i, 3, L"(?!") == 0) {
                out += c;  // non-capturing / lookahead: ECMAScript has them
                continue;
            }
            if (error) *error = L"unsupported group syntax near position " + std::to_wstring(i);
            return false;
        }
        ++group;  // plain capturing group
        out += c;
    }
    try {
        re_ = std::wregex(out, flags);
    } catch (const std::regex_error& e) {
        if (error) *error = WidenAscii(e.what());
        return false;
    }
    valid_ = true;
    return true;
}

bool TitlePattern::Match(const std::wstring& s, std::map<std::string, std::wstring>* groups) const {
    if (!valid_) return false;
    std::wsmatch m;
    if (!std::regex_search(s, m, re_)) return false;
    if (groups) {
        groups->clear();
        for (const auto& kv : names_)
            if (static_cast<size_t>(kv.second) < m.size() && m[kv.second].matched) (*groups)[kv.first] = m[kv.second].str();
    }
    return true;
}

std::wstring TitlePattern::Remove(const std::wstring& s) const {
    if (!valid_) return s;
    return std::regex_replace(s, re_, std::wstring());
}

static std::wstring CollapseSpaces(const std::wstring& s) {
    std::wstring out;
    bool space = false;
    for (wchar_t c : s) {
        if (c == L' ' || c == L'\t') {
            if (!space) out += L' ';
            space = true;
        } else {
            out += c;
            space = false;
        }
    }
    return out;
}

// removes leftover empty "[]" / "()" (with spaces inside)
static std::wstring DropEmptyBrackets(const std::wstring& s) {
    std::wstring out = s;
    for (const wchar_t* pair : {L"[]", L"()"}) {
        for (;;) {
            size_t open = out.find(pair[0]);
            bool changed = false;
            while (open != std::wstring::npos) {
                size_t j = open + 1;
                while (j < out.size() && out[j] == L' ') ++j;
                if (j < out.size() && out[j] == pair[1]) {
                    size_t a = open;
                    while (a > 0 && out[a - 1] == L' ') --a;
                    out.erase(a, j + 1 - a);
                    changed = true;
                    break;
                }
                open = out.find(pair[0], open + 1);
            }
            if (!changed) break;
        }
    }
    return out;
}

static std::wstring TrimChars(const std::wstring& s, const wchar_t* chars) {
    size_t a = s.find_first_not_of(chars);
    if (a == std::wstring::npos) return std::wstring();
    size_t b = s.find_last_not_of(chars);
    return s.substr(a, b - a + 1);
}

bool ParseTitle(const TitlePattern& regex, const TitlePattern* paused, const std::wstring& windowTitle, ParsedTitle& out) {
    std::map<std::string, std::wstring> g;
    if (!regex.Match(windowTitle, &g)) return false;
    auto get = [&g](const char* k) {
        auto it = g.find(k);
        return it == g.end() ? std::wstring() : Trim(it->second);
    };
    std::wstring text = get("text");
    if (text.empty() && !get("title").empty()) text = TrimChars(get("artist") + L" - " + get("title"), L" -");
    bool isPaused = paused && paused->valid() && paused->Search(windowTitle);
    if (isPaused) {
        // the pause marker is not part of the track: keep the text stable between play and pause
        text = paused->Remove(text);
        text = DropEmptyBrackets(text);
        text = TrimChars(CollapseSpaces(text), L" -");
    }
    if (text.empty()) return false;
    out.text = text;
    out.artist = get("artist");
    out.title = get("title");
    out.paused = isPaused;
    return true;
}

}  // namespace wmpb
