#include "driver.h"

#include "generic.h"
#include "winamp.h"
#include "wmp.h"

namespace wmpb {

std::unique_ptr<IPlayerDriver> MakeDriver(const Player& player) {
    if (player.driver == "winamp") return std::make_unique<WinampDriver>(player);
    if (player.driver == "wmp") return std::make_unique<WmpDriver>(player);
    return std::make_unique<GenericDriver>(player);
}

}  // namespace wmpb
