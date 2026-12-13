// Which audio files does a player hold open? (what psutil.Process.open_files did in the Python version)
#pragma once
#include <string>
#include <vector>

#include "common.h"

namespace wmpb {

// Process ids of all processes whose executable name is in exeNames (lower case).
std::vector<DWORD> PidsOfExes(const std::vector<std::wstring>& exeNames);

// True when the system handle table can be read and the "File" object type was recognised.
bool OpenFilesApiWorks();

// Audio files opened by those processes, as normal paths ("C:\Music\a.mp3").
std::vector<std::wstring> OpenAudioFiles(const std::vector<std::wstring>& exeNames);

}  // namespace wmpb
