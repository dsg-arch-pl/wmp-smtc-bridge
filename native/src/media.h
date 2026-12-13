// Tags, length and cover art of an audio file, through the Windows Runtime
// (StorageFile music properties and thumbnails): no tag-reading library is linked in.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <unknwn.h>

#include <string>

#include <winrt/Windows.Storage.Streams.h>

namespace wmpb {

struct TrackInfo {
    std::wstring title;
    std::wstring artist;
    std::wstring album;
    double duration = 0;     // seconds, 0 = unknown
    bool tagged = false;     // the file has a real title tag (not just the file name)
};

TrackInfo ReadTags(const std::wstring& path);

// Embedded album art (via the shell thumbnail) or cover.jpg / folder.jpg next to the file.
// An empty reference (operator bool == false) means "no cover".
winrt::Windows::Storage::Streams::RandomAccessStreamReference LoadCover(const std::wstring& path);

}  // namespace wmpb
