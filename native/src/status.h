// Plain-text status report (--status) and the config template (--open-config).
#pragma once

namespace wmpb {
void ShowStatus();      // writes status.txt into the data folder and opens it
void OpenConfig();      // creates config.json from a template if missing and opens it
}
