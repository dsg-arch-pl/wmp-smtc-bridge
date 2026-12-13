#pragma once
#include <string>

namespace wmpb {

// Runs the SMTC bridge of one player until the process is ended. Returns an exit code.
int RunBridge(const std::string& playerId);

}  // namespace wmpb
