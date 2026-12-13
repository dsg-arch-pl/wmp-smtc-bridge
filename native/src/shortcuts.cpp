#include "shortcuts.h"

#include "common.h"

#include <unknwn.h>

#include <objbase.h>
#include <propsys.h>
#include <shlobj.h>
#include <shobjidl.h>

#include <winrt/base.h>

#include <cstring>
#include <cwchar>

namespace wmpb {

namespace {

// PKEY_AppUserModel_ID, spelled out so no extra library has to supply it
const PROPERTYKEY kPkeyAppUserModelId = {
    {0x9F4C2855, 0x9F79, 0x4B39, {0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3}}, 5};

std::wstring KnownFolder(REFKNOWNFOLDERID id) {
    PWSTR p = nullptr;
    std::wstring out;
    if (SUCCEEDED(SHGetKnownFolderPath(id, 0, nullptr, &p)) && p) {
        out = p;
        CoTaskMemFree(p);
    }
    return out;
}

std::wstring SafeFileName(std::wstring name) {
    for (auto& ch : name)
        if (wcschr(L"<>:\"/\\|?*", ch)) ch = L'_';
    name = Trim(name);
    while (!name.empty() && (name.back() == L'.' || name.back() == L' ')) name.pop_back();
    return name.empty() ? std::wstring(L"Media") : name;
}

}  // namespace

bool CreateLink(const std::wstring& lnkPath, const std::wstring& target, const std::wstring& args,
                const std::wstring& workDir, const std::wstring& iconPath, const std::wstring& description,
                const wchar_t* appId) {
    try {
        winrt::com_ptr<IShellLinkW> link;
        winrt::check_hresult(CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(link.put())));
        link->SetPath(target.c_str());
        link->SetArguments(args.c_str());
        if (!workDir.empty()) link->SetWorkingDirectory(workDir.c_str());
        if (!description.empty()) link->SetDescription(description.c_str());
        if (!iconPath.empty()) link->SetIconLocation(iconPath.c_str(), 0);

        if (appId && *appId) {
            auto store = link.as<IPropertyStore>();
            PROPVARIANT pv;
            PropVariantInit(&pv);
            size_t bytes = (wcslen(appId) + 1) * sizeof(wchar_t);
            pv.vt = VT_LPWSTR;
            pv.pwszVal = static_cast<LPWSTR>(CoTaskMemAlloc(bytes));
            if (!pv.pwszVal) return false;
            memcpy(pv.pwszVal, appId, bytes);
            HRESULT hr = store->SetValue(kPkeyAppUserModelId, pv);
            PropVariantClear(&pv);
            winrt::check_hresult(hr);
            winrt::check_hresult(store->Commit());
        }
        auto file = link.as<IPersistFile>();
        winrt::check_hresult(file->Save(lnkPath.c_str(), TRUE));
        return true;
    } catch (winrt::hresult_error const& e) {
        Logf(L"Could not create '%s': %s", lnkPath.c_str(), e.message().c_str());
        return false;
    }
}

std::wstring SourceShortcutFolder() {
    std::wstring name = L"WMP-SMTC Bridge";
    if (*kSuffix) name += L" (native)";
    return KnownFolder(FOLDERID_Programs) + L"\\" + name;
}

std::wstring SourceShortcutPath(const Player& p) {
    return SourceShortcutFolder() + L"\\" + SafeFileName(SourceName(p)) + L".lnk";
}

bool CreateSourceShortcut(const Player& p, const std::wstring& playerExe) {
    std::wstring folder = SourceShortcutFolder();
    CreateDirectoryW(folder.c_str(), nullptr);
    std::wstring exe = playerExe.empty() ? FindPlayerExe(p) : playerExe;
    std::wstring self = ExePath();
    std::wstring args = L"--launch " + Utf8ToWide(p.id);
    if (!exe.empty()) args += L" \"" + exe + L"\"";
    return CreateLink(SourceShortcutPath(p), self, args, FolderOf(self), exe, p.name + L" (" + kAppName + L")",
                      p.appId.c_str());
}

bool EnsureSourceShortcut(const Player& p, const std::wstring& playerExe) {
    DWORD a = GetFileAttributesW(SourceShortcutPath(p).c_str());
    if (a != INVALID_FILE_ATTRIBUTES) return false;
    return CreateSourceShortcut(p, playerExe);
}

int RemoveSourceShortcuts() {
    std::wstring folder = SourceShortcutFolder();
    WIN32_FIND_DATAW fd;
    HANDLE h = FindFirstFileW((folder + L"\\*.lnk").c_str(), &fd);
    int n = 0;
    if (h != INVALID_HANDLE_VALUE) {
        do {
            if (DeleteFileW((folder + L"\\" + fd.cFileName).c_str())) ++n;
        } while (FindNextFileW(h, &fd));
        FindClose(h);
    }
    RemoveDirectoryW(folder.c_str());
    return n;
}

}  // namespace wmpb
