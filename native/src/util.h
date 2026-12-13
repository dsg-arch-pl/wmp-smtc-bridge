// Pure helpers (no Windows calls): strings, paths, versions, a small JSON reader.
// Kept free of <windows.h> so they can be unit-tested on any platform.
#pragma once
#include <string>
#include <utility>
#include <vector>

namespace wmpb {

std::wstring ToLower(std::wstring s);
std::wstring Trim(const std::wstring& s);
std::wstring ReplaceAll(std::wstring text, const std::wstring& from, const std::wstring& to);

// Paths: both '\' and '/' separate folders.
std::wstring FileName(const std::wstring& path);   // "C:\a\b.mp3" -> "b.mp3"
std::wstring FileStem(const std::wstring& path);   // "C:\a\b.mp3" -> "b"
std::wstring FileExt(const std::wstring& path);    // "C:\a\b.MP3" -> ".mp3" (lower case)
std::wstring FolderOf(const std::wstring& path);   // "C:\a\b.mp3" -> "C:\a"

// "Artist - Title" -> true; anything else -> false and artist stays empty.
bool SplitArtistTitle(const std::wstring& text, std::wstring& artist, std::wstring& title);

// "v1.3.0" -> {1,3,0}; text after the numbers (e.g. "-rc1") is ignored.
std::vector<int> ParseVersion(const std::wstring& text);
bool IsNewerVersion(const std::wstring& latest, const std::wstring& current);

bool IsAudioExtension(const std::wstring& lowerExt);

// Plain conversions for identifiers / library messages (code points above 0x7F become '?').
std::string NarrowAscii(const std::wstring& s);
std::wstring WidenAscii(const std::string& s);

// ---- JSON (enough for config.json and the GitHub API answer)
struct Json {
    enum class Type { Null, Bool, Number, String, Array, Object };
    Type type = Type::Null;
    bool boolean = false;
    double number = 0;
    std::string string;                                  // UTF-8
    std::vector<Json> array;
    std::vector<std::pair<std::string, Json>> object;    // keeps file order

    const Json* Get(const std::string& key) const;       // nullptr when absent / not an object
    std::string StringOr(const std::string& key, const std::string& def) const;
    bool BoolOr(const std::string& key, bool def) const;
    double NumberOr(const std::string& key, double def) const;
};

// Accepts a UTF-8 BOM. Returns false (and fills *error) on malformed input.
bool ParseJson(const std::string& text, Json& out, std::string* error = nullptr);

// GitHub "latest release" answer -> version ("1.3.0", without the 'v') and page URL.
// Drafts, pre-releases and URLs outside https://github.com/<repo>/ are rejected.
bool ParseRelease(const std::string& body, const std::string& repo, std::wstring& version, std::wstring& url);

}  // namespace wmpb
