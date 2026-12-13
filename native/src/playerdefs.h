// The table of players: built-in ones plus "custom_players" from config.json (pure logic).
#pragma once
#include <string>
#include <utility>
#include <vector>

#include "util.h"

namespace wmpb {

struct Player {
    std::string id;                    // "winamp"
    std::vector<std::wstring> exes;    // lower-case file names
    std::wstring windowClass;          // main window class (wmp, winamp)
    std::wstring appId;                // AppUserModelID (no spaces)
    std::wstring name;                 // default source name
    std::wstring folder;               // typical install folder name
    std::string driver;                // "winamp" | "wmp" | "generic"
    std::wstring titleRegex;           // generic: pattern with a "text" group (Python flavour)
    std::wstring pausedRegex;          // generic: searched in the title
    std::vector<std::pair<std::string, std::wstring>> cli;  // generic: command line per button
    bool implemented = false;          // is there a driver in this build?
};

std::vector<Player> BuiltinPlayers();
// Built-in players, with config["custom_players"] merged in: new players need an "exe",
// existing ones can have single keys overridden (the rest is kept).
// widen: converts the UTF-8 strings of the config (default: ASCII only).
std::vector<Player> BuildPlayers(const Json& config, std::wstring (*widen)(const std::string&) = nullptr);

}  // namespace wmpb
