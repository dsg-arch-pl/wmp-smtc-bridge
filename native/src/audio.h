// Is a player making sound right now? Asked of Windows' own audio sessions, so it does not depend on
// the player's window at all: a playing player has an ACTIVE audio session, a paused or stopped one does not.
// This is the dependable source of the play / pause state when a player's controls cannot be read
// (WMP hides or rebuilds its transport bar, foobar2000 shows no "paused" in the title, ...).
#pragma once
#include <vector>

#include "common.h"

namespace wmpb {

enum class AudioState {
    Unknown,   // none of the processes has an audio session (nothing was ever played, or no sound device)
    Idle,      // the processes have sessions, but none is active: paused or stopped
    Playing,   // at least one session is active
};

// Needs COM on the calling thread (the bridge's main thread has it).
AudioState GetAudioState(const std::vector<DWORD>& pids);

}  // namespace wmpb
