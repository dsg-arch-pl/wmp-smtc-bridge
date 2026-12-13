#include "media.h"

#include <windows.h>

#include <chrono>

#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Storage.FileProperties.h>
#include <winrt/Windows.Storage.h>

#include "common.h"

using namespace winrt::Windows::Storage;
using namespace winrt::Windows::Storage::FileProperties;
using namespace winrt::Windows::Storage::Streams;

namespace wmpb {

TrackInfo ReadTags(const std::wstring& path) {
    TrackInfo t;
    t.title = FileStem(path);
    try {
        StorageFile file = StorageFile::GetFileFromPathAsync(path).get();
        MusicProperties music = file.Properties().GetMusicPropertiesAsync().get();
        std::wstring title = std::wstring(music.Title().c_str());
        if (!Trim(title).empty()) {
            t.title = title;
            t.tagged = true;
        }
        t.artist = std::wstring(music.Artist().c_str());
        t.album = std::wstring(music.Album().c_str());
        t.duration = std::chrono::duration<double>(music.Duration()).count();
    } catch (winrt::hresult_error const& e) {
        Logf(L"Tags of '%s' unavailable: %s", FileName(path).c_str(), e.message().c_str());
    }
    return t;
}

static bool FileExists(const std::wstring& path) {
    DWORD a = GetFileAttributesW(path.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

RandomAccessStreamReference LoadCover(const std::wstring& path) {
    try {
        StorageFile file = StorageFile::GetFileFromPathAsync(path).get();
        StorageItemThumbnail thumb = file.GetThumbnailAsync(ThumbnailMode::MusicView, 512).get();
        // Without embedded art Windows answers with a generic icon: that is not a cover.
        if (thumb && thumb.Type() == ThumbnailType::Image && thumb.Size() > 0)
            return RandomAccessStreamReference::CreateFromStream(thumb);
    } catch (winrt::hresult_error const& e) {
        Logf(L"Thumbnail of '%s' unavailable: %s", FileName(path).c_str(), e.message().c_str());
    }
    static const wchar_t* const kNames[] = {L"cover.jpg", L"folder.jpg", L"album.jpg", L"front.jpg", L"cover.png", L"folder.png"};
    std::wstring dir = FolderOf(path);
    for (const wchar_t* name : kNames) {
        std::wstring candidate = dir + L"\\" + name;
        if (!FileExists(candidate)) continue;
        try {
            StorageFile img = StorageFile::GetFileFromPathAsync(candidate).get();
            return RandomAccessStreamReference::CreateFromFile(img);
        } catch (winrt::hresult_error const&) {
        }
    }
    return nullptr;
}

}  // namespace wmpb
