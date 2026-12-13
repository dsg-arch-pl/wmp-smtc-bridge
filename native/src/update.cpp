#include "update.h"

#include "common.h"

#include <shellapi.h>
#include <winhttp.h>

#include <ctime>
#include <string>

namespace wmpb {

namespace {

std::wstring StatePath() { return DataDir() + L"\\update.json"; }
std::wstring LogPath() { return DataDir() + L"\\update.log"; }

std::string ReadAll(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return std::string();
    std::string data;
    char buf[2048];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) data.append(buf, got);
    CloseHandle(h);
    return data;
}

void WriteAll(const std::wstring& path, const std::string& data) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD w = 0;
    WriteFile(h, data.data(), static_cast<DWORD>(data.size()), &w, nullptr);
    CloseHandle(h);
}

void LogUpdate(const std::wstring& line) {
    OpenLog(L"update.log");
    Log(line);
}

struct State {
    double lastCheck = 0;
    std::string latest, skipped;
};

State LoadState() {
    State s;
    Json j;
    if (ParseJson(ReadAll(StatePath()), j) && j.type == Json::Type::Object) {
        s.lastCheck = j.NumberOr("last_check", 0);
        s.latest = j.StringOr("latest", "");
        s.skipped = j.StringOr("skipped", "");
    }
    return s;
}

void SaveState(const State& s) {
    std::string out = "{\n  \"last_check\": " + std::to_string(static_cast<long long>(s.lastCheck)) +
                      ",\n  \"latest\": \"" + s.latest + "\",\n  \"skipped\": \"" + s.skipped + "\"\n}\n";
    WriteAll(StatePath(), out);
}

// GET https://api.github.com/<path>; false on any error (the reason goes into *error)
bool HttpGet(const std::wstring& path, std::string& body, std::wstring& error) {
    HINTERNET session = WinHttpOpen((std::wstring(L"wmp-smtc-bridge/") + kVersion).c_str(),
                                    WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME,
                                    WINHTTP_NO_PROXY_BYPASS, 0);
    if (!session) {
        error = L"WinHttpOpen failed: " + std::to_wstring(GetLastError());
        return false;
    }
    WinHttpSetTimeouts(session, 10000, 10000, 15000, 15000);
    HINTERNET connect = WinHttpConnect(session, L"api.github.com", INTERNET_DEFAULT_HTTPS_PORT, 0);
    HINTERNET request = connect ? WinHttpOpenRequest(connect, L"GET", path.c_str(), nullptr, WINHTTP_NO_REFERER,
                                                     WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE)
                                : nullptr;
    bool ok = false;
    if (request) {
        WinHttpAddRequestHeaders(request, L"Accept: application/vnd.github+json", static_cast<DWORD>(-1),
                                 WINHTTP_ADDREQ_FLAG_ADD);
        if (WinHttpSendRequest(request, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0) &&
            WinHttpReceiveResponse(request, nullptr)) {
            DWORD code = 0, size = sizeof(code);
            WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                                WINHTTP_HEADER_NAME_BY_INDEX, &code, &size, WINHTTP_NO_HEADER_INDEX);
            if (code == 200) {
                ok = true;
                for (;;) {
                    DWORD avail = 0;
                    if (!WinHttpQueryDataAvailable(request, &avail) || avail == 0) break;
                    std::string chunk(avail, '\0');
                    DWORD got = 0;
                    if (!WinHttpReadData(request, &chunk[0], avail, &got) || got == 0) break;
                    body.append(chunk, 0, got);
                    if (body.size() > (1u << 20)) break;
                }
            } else {
                error = L"HTTP " + std::to_wstring(code);
            }
        } else {
            error = L"request failed: " + std::to_wstring(GetLastError());
        }
    } else {
        error = L"could not open the connection: " + std::to_wstring(GetLastError());
    }
    if (request) WinHttpCloseHandle(request);
    if (connect) WinHttpCloseHandle(connect);
    WinHttpCloseHandle(session);
    return ok;
}

}  // namespace

int CheckForUpdates(bool autoMode) {
    State state = LoadState();
    const double nowSec = static_cast<double>(std::time(nullptr));
    if (autoMode) {
        double hours = Config().NumberOr("update_interval_hours", 24);
        if (hours < 1) hours = 1;
        if (!CfgBool("check_updates", true) || nowSec - state.lastCheck < hours * 3600) return 0;
    }

    std::string body;
    std::wstring error;
    std::wstring version, url;
    const std::string repo = NarrowAscii(kRepo);
    bool ok = HttpGet(L"/repos/" + std::wstring(kRepo) + L"/releases/latest", body, error) &&
              ParseRelease(body, repo, version, url);
    if (!ok) {
        LogUpdate(L"check failed: " + (error.empty() ? std::wstring(L"no usable release in the answer") : error));
        if (!autoMode) MsgBox(Tr("update_fail", {{L"log", LogPath()}}), MB_OK | MB_ICONERROR);
        return 1;
    }
    state.lastCheck = nowSec;
    state.latest = NarrowAscii(version);
    SaveState(state);

    if (!IsNewerVersion(version, kVersion)) {
        if (!autoMode) MsgBox(Tr("update_none"));
        return 0;
    }
    if (autoMode && state.skipped == state.latest) return 0;
    int answer = MsgBox(Tr("update_available", {{L"new", version}}), MB_YESNOCANCEL | MB_ICONINFORMATION);
    if (answer == IDYES) {
        ShellExecuteW(nullptr, L"open", url.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
    } else if (answer != IDNO) {  // Cancel: do not ask again for this version
        state.skipped = state.latest;
        SaveState(state);
    }
    return 0;
}

}  // namespace wmpb
