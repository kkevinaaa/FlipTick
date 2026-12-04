#pragma once
#include "../config/Settings.h"

namespace fliptick {
enum class LoadResult : uint8_t { Loaded, Defaults, Invalid, Unavailable };

class SettingsStore {
public:
    LoadResult load(Settings& settings);
    bool save(const Settings& settings);
};
}
