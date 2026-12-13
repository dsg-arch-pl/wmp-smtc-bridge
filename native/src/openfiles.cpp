#include "openfiles.h"

#include <tlhelp32.h>

#include <algorithm>
#include <map>
#include <set>

namespace wmpb {

namespace {

// Layout of SystemExtendedHandleInformation (undocumented, stable since Windows Vista).
struct HandleEntryEx {
    PVOID Object;
    ULONG_PTR UniqueProcessId;
    ULONG_PTR HandleValue;
    ULONG GrantedAccess;
    USHORT CreatorBackTraceIndex;
    USHORT ObjectTypeIndex;
    ULONG HandleAttributes;
    ULONG Reserved;
};
struct HandleInfoEx {
    ULONG_PTR NumberOfHandles;
    ULONG_PTR Reserved;
    HandleEntryEx Handles[1];
};

using NtQuerySystemInformationFn = LONG(NTAPI*)(ULONG, PVOID, ULONG, PULONG);
constexpr ULONG kSystemExtendedHandleInformation = 64;
constexpr LONG kStatusInfoLengthMismatch = static_cast<LONG>(0xC0000004);

bool QueryHandles(std::vector<BYTE>& buf) {
    static const auto fn = reinterpret_cast<NtQuerySystemInformationFn>(
        GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtQuerySystemInformation"));
    if (!fn) return false;
    size_t size = buf.size() < (1u << 20) ? (1u << 20) : buf.size();
    for (int attempt = 0; attempt < 14; ++attempt) {
        buf.resize(size);
        ULONG needed = 0;
        LONG status = fn(kSystemExtendedHandleInformation, buf.data(), static_cast<ULONG>(buf.size()), &needed);
        if (status >= 0) return true;
        if (status != kStatusInfoLengthMismatch) return false;
        size = needed > size ? static_cast<size_t>(needed) + (1u << 16) : size * 2;
        if (size > (256u << 20)) return false;
    }
    return false;
}

// The object type index of "File" differs between Windows builds: learn it from a file handle
// of our own.
int DetectFileTypeIndex(std::vector<BYTE>& buf) {
    static int cached = -1;
    if (cached >= 0) return cached;
    HANDLE h = CreateFileW(ExePath().c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return -1;
    int found = -1;
    if (QueryHandles(buf)) {
        const auto* info = reinterpret_cast<const HandleInfoEx*>(buf.data());
        const ULONG_PTR me = GetCurrentProcessId();
        for (ULONG_PTR i = 0; i < info->NumberOfHandles; ++i) {
            const HandleEntryEx& e = info->Handles[i];
            if (e.UniqueProcessId == me && e.HandleValue == reinterpret_cast<ULONG_PTR>(h)) {
                found = e.ObjectTypeIndex;
                break;
            }
        }
    }
    CloseHandle(h);
    if (found >= 0) cached = found;
    return found;
}

// Handles with these access masks can block forever when asked for their name (pipes with a
// pending synchronous read); they are never music files, so they are skipped.
bool MaybeBlocking(ULONG access) {
    return access == 0x0012019f || access == 0x001a019f || access == 0x00120189 || access == 0x00100000;
}

std::wstring NormalizePath(const std::wstring& p) {
    if (p.compare(0, 8, L"\\\\?\\UNC\\") == 0) return L"\\\\" + p.substr(8);
    if (p.compare(0, 4, L"\\\\?\\") == 0) return p.substr(4);
    return p;
}

}  // namespace

std::vector<DWORD> PidsOfExes(const std::vector<std::wstring>& exeNames) {
    std::vector<DWORD> pids;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return pids;
    PROCESSENTRY32W e{};
    e.dwSize = sizeof(e);
    for (BOOL ok = Process32FirstW(snap, &e); ok; ok = Process32NextW(snap, &e)) {
        std::wstring name = ToLower(e.szExeFile);
        if (std::find(exeNames.begin(), exeNames.end(), name) != exeNames.end()) pids.push_back(e.th32ProcessID);
    }
    CloseHandle(snap);
    return pids;
}

bool OpenFilesApiWorks() {
    static std::vector<BYTE> probe;
    return DetectFileTypeIndex(probe) >= 0;
}

std::vector<std::wstring> OpenAudioFiles(const std::vector<std::wstring>& exeNames) {
    std::vector<std::wstring> result;
    std::vector<DWORD> pidList = PidsOfExes(exeNames);
    if (pidList.empty()) return result;
    std::set<ULONG_PTR> pids(pidList.begin(), pidList.end());

    static std::vector<BYTE> buf;  // reused between polls (only the polling thread calls this)
    int fileType = DetectFileTypeIndex(buf);
    if (fileType < 0 || !QueryHandles(buf)) return result;
    const auto* info = reinterpret_cast<const HandleInfoEx*>(buf.data());

    std::map<ULONG_PTR, HANDLE> procs;
    for (ULONG_PTR i = 0; i < info->NumberOfHandles; ++i) {
        const HandleEntryEx& e = info->Handles[i];
        if (e.ObjectTypeIndex != fileType || !pids.count(e.UniqueProcessId) || MaybeBlocking(e.GrantedAccess)) continue;
        HANDLE& proc = procs[e.UniqueProcessId];
        if (!proc) proc = OpenProcess(PROCESS_DUP_HANDLE, FALSE, static_cast<DWORD>(e.UniqueProcessId));
        if (!proc) continue;
        HANDLE dup = nullptr;
        if (!DuplicateHandle(proc, reinterpret_cast<HANDLE>(e.HandleValue), GetCurrentProcess(), &dup, 0, FALSE,
                             DUPLICATE_SAME_ACCESS))
            continue;
        if (GetFileType(dup) == FILE_TYPE_DISK) {
            wchar_t path[1024];
            DWORD n = GetFinalPathNameByHandleW(dup, path, 1024, FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
            if (n > 0 && n < 1024) {
                std::wstring p = NormalizePath(std::wstring(path, n));
                if (IsAudioExtension(FileExt(p)) && std::find(result.begin(), result.end(), p) == result.end())
                    result.push_back(p);
            }
        }
        CloseHandle(dup);
    }
    for (auto& kv : procs)
        if (kv.second) CloseHandle(kv.second);
    return result;
}

}  // namespace wmpb
