// The players the bridge knows (built-in ones plus "custom_players" from config.json) and the
// lookups that need Windows: installed location, source names, which ones the watcher follows.
#pragma once
#include <string>
#include <vector>

#include "playerdefs.h"

namespace wmpb {

const std::vector<Player>& Players();
const Player* FindPlayer(const std::string& id);

std::wstring SourceName(const Player& p);        // config "source_names" or the default name
std::wstring FindPlayerExe(const Player& p);     // installed executable, or empty
std::vector<std::string> EnabledPlayers();       // players the watcher follows (config "players")
bool MatchesExe(const Player& p, const std::wstring& lowerExeName);

}  // namespace wmpb
