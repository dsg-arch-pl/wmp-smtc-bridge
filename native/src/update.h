// Update check against the latest GitHub release (WinHTTP, no extra libraries).
// Nothing is downloaded or installed: a dialog offers to open the release page.
#pragma once

namespace wmpb {

// autoMode: what the watcher runs (once per interval, silent unless there is news).
// Manual: always shows a result. Returns 0 when the check worked, 1 when it failed.
int CheckForUpdates(bool autoMode);

}  // namespace wmpb
