#include "SettingsStore.h"
#include <Preferences.h>

namespace fliptick {
namespace {
constexpr uint32_t kMagic = 0x46544B31;
constexpr uint32_t kVersion = 1;
constexpr unsigned kWords = 11;
// Fixed uint32_t wire format, no persisted C++ bool or struct padding.
void encode(const Settings& s, uint32_t (&w)[kWords]) {
    w[0] = kMagic;
    w[1] = kVersion;
    for (unsigned i = 0; i < 4; ++i) w[i + 2] = s.faceMinutes[i];
    w[6] = s.screenOffSeconds;
    w[7] = s.maxPauseSeconds;
    w[8] = s.alarmSeconds;
    w[9] = s.completionSeconds;
    w[10] = s.alarmEnabled ? 1 : 0;
}
}

LoadResult SettingsStore::load(Settings& settings) {
    settings = Settings{};
    Preferences prefs;
    if (!prefs.begin("fliptick", false)) return LoadResult::Unavailable;
    if (!prefs.isKey("settings")) {
        prefs.end();
        return LoadResult::Defaults;
    }
    uint32_t w[kWords] = {};
    const bool read = prefs.getBytesLength("settings") == sizeof(w) &&
        prefs.getBytes("settings", w, sizeof(w)) == sizeof(w);
    prefs.end();
    if (!read || w[0] != kMagic || w[1] != kVersion || w[10] > 1) return LoadResult::Invalid;
    for (unsigned i = 2; i < 6; ++i) if (w[i] > UINT16_MAX) return LoadResult::Invalid;
    if (w[8] > UINT16_MAX || w[9] > UINT16_MAX) return LoadResult::Invalid;
    Settings candidate;
    for (unsigned i = 0; i < 4; ++i) candidate.faceMinutes[i] = uint16_t(w[i + 2]);
    candidate.screenOffSeconds = w[6];
    candidate.maxPauseSeconds = w[7];
    candidate.alarmSeconds = uint16_t(w[8]);
    candidate.completionSeconds = uint16_t(w[9]);
    candidate.alarmEnabled = w[10] != 0;
    if (!validSettings(candidate)) return LoadResult::Invalid;
    settings = candidate;
    return LoadResult::Loaded;
}

bool SettingsStore::save(const Settings& settings) {
    if (!validSettings(settings)) return false;
    uint32_t w[kWords] = {};
    encode(settings, w);
    Preferences prefs;
    if (!prefs.begin("fliptick", false)) return false;
    // One NVS blob; never rewrite it every frame or persist a debug overlay.
    const bool saved = prefs.putBytes("settings", w, sizeof(w)) == sizeof(w);
    prefs.end();
    return saved;
}
}
