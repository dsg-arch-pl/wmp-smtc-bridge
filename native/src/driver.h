// The interface between the bridge and a player driver.
#pragma once
#include <memory>
#include <string>

#include "common.h"
#include "players.h"

namespace wmpb {

struct PlayerState {
    bool present = false;       // the player is running
    bool busy = false;          // the player did not answer in time: keep the previous state
    std::wstring file;          // full path of the playing file ("" for streams / unknown)
    std::wstring title;         // the player's own text for the entry ("Artist - Title"), if any
    std::wstring key;           // identity of the entry (path or text), "" when nothing plays
    bool playing = false;
    bool playKnown = true;      // false: the driver could not tell (the bridge then keeps / asks elsewhere)
    bool stopped = true;
    double position = -1;       // seconds, -1 = unknown (the bridge then estimates it)
    double duration = -1;       // seconds, -1 = unknown (the bridge then uses the file tags)
};

class IPlayerDriver {
public:
    virtual ~IPlayerDriver() = default;
    virtual PlayerState Poll() = 0;
    virtual void Command(const std::string& name) = 0;   // "play" | "pause" | "next" | "previous"
    virtual void Seek(double seconds) = 0;
    virtual std::wstring ExePath() = 0;                  // of the running player, "" if unknown
    virtual bool CanSeek() const = 0;
    virtual int Debounce() const { return 1; }           // polls a play/pause change must persist
    virtual bool SmtcFallback() const { return false; }  // ask the player's own SMTC session for the play state
    virtual void SetDuration(double /*seconds*/) {}      // length of the current track (some drivers need it to seek)
};

std::unique_ptr<IPlayerDriver> MakeDriver(const Player& player);

}  // namespace wmpb
