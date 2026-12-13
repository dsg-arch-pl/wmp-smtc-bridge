#include "util.h"

#include <cstdlib>
#include <cwctype>

namespace wmpb {

std::wstring ToLower(std::wstring s) {
    for (auto& ch : s) ch = static_cast<wchar_t>(std::towlower(static_cast<wint_t>(ch)));
    return s;
}

std::wstring Trim(const std::wstring& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::iswspace(static_cast<wint_t>(s[a]))) ++a;
    while (b > a && std::iswspace(static_cast<wint_t>(s[b - 1]))) --b;
    return s.substr(a, b - a);
}

std::wstring ReplaceAll(std::wstring text, const std::wstring& from, const std::wstring& to) {
    if (from.empty()) return text;
    size_t pos = 0;
    while ((pos = text.find(from, pos)) != std::wstring::npos) {
        text.replace(pos, from.size(), to);
        pos += to.size();
    }
    return text;
}

static size_t LastSeparator(const std::wstring& path) {
    return path.find_last_of(L"\\/");
}

std::wstring FileName(const std::wstring& path) {
    size_t p = LastSeparator(path);
    return p == std::wstring::npos ? path : path.substr(p + 1);
}

std::wstring FileStem(const std::wstring& path) {
    std::wstring name = FileName(path);
    size_t dot = name.find_last_of(L'.');
    return (dot == std::wstring::npos || dot == 0) ? name : name.substr(0, dot);
}

std::wstring FileExt(const std::wstring& path) {
    std::wstring name = FileName(path);
    size_t dot = name.find_last_of(L'.');
    return (dot == std::wstring::npos || dot == 0) ? std::wstring() : ToLower(name.substr(dot));
}

std::wstring FolderOf(const std::wstring& path) {
    size_t p = LastSeparator(path);
    return p == std::wstring::npos ? std::wstring() : path.substr(0, p);
}

bool SplitArtistTitle(const std::wstring& text, std::wstring& artist, std::wstring& title) {
    artist.clear();
    title = Trim(text);
    size_t p = title.find(L" - ");
    if (p == std::wstring::npos) return false;
    std::wstring a = Trim(title.substr(0, p));
    std::wstring t = Trim(title.substr(p + 3));
    if (a.empty() || t.empty()) return false;
    artist = a;
    title = t;
    return true;
}

std::vector<int> ParseVersion(const std::wstring& text) {
    std::vector<int> out;
    size_t i = 0;
    while (i < text.size() && std::iswspace(static_cast<wint_t>(text[i]))) ++i;
    if (i < text.size() && (text[i] == L'v' || text[i] == L'V')) ++i;
    if (i >= text.size() || !std::iswdigit(static_cast<wint_t>(text[i]))) return out;
    while (i < text.size()) {
        int value = 0;
        bool any = false;
        while (i < text.size() && std::iswdigit(static_cast<wint_t>(text[i]))) {
            value = value * 10 + (text[i] - L'0');
            any = true;
            ++i;
        }
        if (!any) break;
        out.push_back(value);
        if (i < text.size() && text[i] == L'.' && i + 1 < text.size() &&
            std::iswdigit(static_cast<wint_t>(text[i + 1]))) {
            ++i;
        } else {
            break;
        }
    }
    return out;
}

bool IsNewerVersion(const std::wstring& latest, const std::wstring& current) {
    std::vector<int> a = ParseVersion(latest), b = ParseVersion(current);
    if (a.empty() || b.empty()) return false;
    size_t n = a.size() > b.size() ? a.size() : b.size();
    a.resize(n, 0);
    b.resize(n, 0);
    return a > b;
}

bool IsAudioExtension(const std::wstring& e) {
    static const wchar_t* const kExts[] = {L".mp3", L".flac", L".m4a", L".mp4", L".wma", L".ogg",
                                           L".opus", L".wav", L".aac", L".mp2", L".mpc"};
    for (const wchar_t* x : kExts)
        if (e == x) return true;
    return false;
}

std::string NarrowAscii(const std::wstring& s) {
    std::string out;
    for (wchar_t c : s) out += (c > 0 && c < 0x80) ? static_cast<char>(c) : '?';
    return out;
}

std::wstring WidenAscii(const std::string& s) {
    std::wstring out;
    for (unsigned char c : s) out += static_cast<wchar_t>(c);
    return out;
}

// ---------------------------------------------------------------- JSON
const Json* Json::Get(const std::string& key) const {
    if (type != Type::Object) return nullptr;
    for (const auto& kv : object)
        if (kv.first == key) return &kv.second;
    return nullptr;
}

std::string Json::StringOr(const std::string& key, const std::string& def) const {
    const Json* v = Get(key);
    return (v && v->type == Type::String) ? v->string : def;
}

bool Json::BoolOr(const std::string& key, bool def) const {
    const Json* v = Get(key);
    return (v && v->type == Type::Bool) ? v->boolean : def;
}

double Json::NumberOr(const std::string& key, double def) const {
    const Json* v = Get(key);
    return (v && v->type == Type::Number) ? v->number : def;
}

namespace {

class Parser {
public:
    explicit Parser(const std::string& t) : t_(t) {}

    bool Run(Json& out, std::string* error) {
        if (t_.compare(0, 3, "\xEF\xBB\xBF") == 0) p_ = 3;
        SkipWs();
        if (!Value(out, 0)) return Fail(error);
        SkipWs();
        if (p_ != t_.size()) {
            err_ = "unexpected data after the value";
            return Fail(error);
        }
        return true;
    }

private:
    const std::string& t_;
    size_t p_ = 0;
    std::string err_;

    bool Fail(std::string* error) {
        if (error) *error = err_ + " at offset " + std::to_string(p_);
        return false;
    }
    bool Err(const char* m) {
        err_ = m;
        return false;
    }
    void SkipWs() {
        while (p_ < t_.size() && (t_[p_] == ' ' || t_[p_] == '\t' || t_[p_] == '\r' || t_[p_] == '\n')) ++p_;
    }
    bool Lit(const char* word) {
        size_t n = std::char_traits<char>::length(word);
        if (t_.compare(p_, n, word) != 0) return Err("invalid literal");
        p_ += n;
        return true;
    }

    static void AppendUtf8(std::string& s, unsigned cp) {
        if (cp < 0x80) {
            s += static_cast<char>(cp);
        } else if (cp < 0x800) {
            s += static_cast<char>(0xC0 | (cp >> 6));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        } else if (cp < 0x10000) {
            s += static_cast<char>(0xE0 | (cp >> 12));
            s += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            s += static_cast<char>(0xF0 | (cp >> 18));
            s += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            s += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            s += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }

    bool Hex4(unsigned& out) {
        if (p_ + 4 > t_.size()) return Err("short \\u escape");
        out = 0;
        for (int i = 0; i < 4; ++i) {
            char c = t_[p_++];
            out <<= 4;
            if (c >= '0' && c <= '9') out |= static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') out |= static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') out |= static_cast<unsigned>(c - 'A' + 10);
            else return Err("bad \\u escape");
        }
        return true;
    }

    bool String(std::string& out) {
        ++p_;  // opening quote
        out.clear();
        while (p_ < t_.size()) {
            char c = t_[p_++];
            if (c == '"') return true;
            if (static_cast<unsigned char>(c) < 0x20) return Err("control character in string");
            if (c != '\\') {
                out += c;
                continue;
            }
            if (p_ >= t_.size()) break;
            char e = t_[p_++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    unsigned cp = 0;
                    if (!Hex4(cp)) return false;
                    if (cp >= 0xD800 && cp < 0xDC00 && p_ + 1 < t_.size() && t_[p_] == '\\' && t_[p_ + 1] == 'u') {
                        p_ += 2;
                        unsigned lo = 0;
                        if (!Hex4(lo)) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    }
                    AppendUtf8(out, cp);
                    break;
                }
                default: return Err("bad escape");
            }
        }
        return Err("unterminated string");
    }

    bool Value(Json& out, int depth) {
        if (depth > 64) return Err("nesting too deep");
        SkipWs();
        if (p_ >= t_.size()) return Err("unexpected end");
        char c = t_[p_];
        if (c == '{') {
            out.type = Json::Type::Object;
            ++p_;
            SkipWs();
            if (p_ < t_.size() && t_[p_] == '}') { ++p_; return true; }
            for (;;) {
                SkipWs();
                if (p_ >= t_.size() || t_[p_] != '"') return Err("object key expected");
                std::string key;
                if (!String(key)) return false;
                SkipWs();
                if (p_ >= t_.size() || t_[p_] != ':') return Err("':' expected");
                ++p_;
                Json v;
                if (!Value(v, depth + 1)) return false;
                out.object.emplace_back(std::move(key), std::move(v));
                SkipWs();
                if (p_ < t_.size() && t_[p_] == ',') { ++p_; continue; }
                if (p_ < t_.size() && t_[p_] == '}') { ++p_; return true; }
                return Err("',' or '}' expected");
            }
        }
        if (c == '[') {
            out.type = Json::Type::Array;
            ++p_;
            SkipWs();
            if (p_ < t_.size() && t_[p_] == ']') { ++p_; return true; }
            for (;;) {
                Json v;
                if (!Value(v, depth + 1)) return false;
                out.array.push_back(std::move(v));
                SkipWs();
                if (p_ < t_.size() && t_[p_] == ',') { ++p_; continue; }
                if (p_ < t_.size() && t_[p_] == ']') { ++p_; return true; }
                return Err("',' or ']' expected");
            }
        }
        if (c == '"') {
            out.type = Json::Type::String;
            return String(out.string);
        }
        if (c == 't') { out.type = Json::Type::Bool; out.boolean = true; return Lit("true"); }
        if (c == 'f') { out.type = Json::Type::Bool; out.boolean = false; return Lit("false"); }
        if (c == 'n') { out.type = Json::Type::Null; return Lit("null"); }
        if (c == '-' || (c >= '0' && c <= '9')) {
            const char* start = t_.c_str() + p_;
            char* end = nullptr;
            out.number = std::strtod(start, &end);
            if (end == start) return Err("bad number");
            out.type = Json::Type::Number;
            p_ += static_cast<size_t>(end - start);
            return true;
        }
        return Err("unexpected character");
    }
};

}  // namespace

bool ParseJson(const std::string& text, Json& out, std::string* error) {
    out = Json();
    Parser parser(text);
    return parser.Run(out, error);
}

bool ParseRelease(const std::string& body, const std::string& repo, std::wstring& version, std::wstring& url) {
    Json j;
    if (!ParseJson(body, j) || j.type != Json::Type::Object) return false;
    if (j.BoolOr("draft", false) || j.BoolOr("prerelease", false)) return false;
    std::string tag = j.StringOr("tag_name", "");
    std::string page = j.StringOr("html_url", "");
    while (!tag.empty() && (tag[0] == 'v' || tag[0] == 'V')) tag.erase(0, 1);
    if (ParseVersion(WidenAscii(tag)).empty()) return false;
    const std::string prefix = "https://github.com/" + repo + "/";
    if (page.compare(0, prefix.size(), prefix) != 0) return false;
    version = WidenAscii(tag);
    url = WidenAscii(page);
    return true;
}

}  // namespace wmpb
