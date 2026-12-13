// Window-title patterns of the generic players. The patterns in config.json use the Python /
// PCRE flavour (named groups (?P<text>...), a leading (?i)); this converts them for std::regex,
// which has neither, so configs written for the Python version keep working.
#pragma once
#include <map>
#include <regex>
#include <string>

namespace wmpb {

class TitlePattern {
public:
    // Returns false and fills *error when the pattern is not usable.
    bool Compile(const std::wstring& pattern, std::wstring* error = nullptr);
    bool valid() const { return valid_; }

    // regex_search semantics; groups gets name -> text for the named groups.
    bool Match(const std::wstring& s, std::map<std::string, std::wstring>* groups = nullptr) const;
    bool Search(const std::wstring& s) const { return Match(s, nullptr); }
    std::wstring Remove(const std::wstring& s) const;  // removes every match

private:
    std::wregex re_;
    std::map<std::string, int> names_;
    bool valid_ = false;
};

struct ParsedTitle {
    std::wstring text, artist, title;
    bool paused = false;
};

// Applies a player's patterns to a window title. false = the window shows no track (stopped / idle).
bool ParseTitle(const TitlePattern& regex, const TitlePattern* paused, const std::wstring& windowTitle, ParsedTitle& out);

}  // namespace wmpb
