#include "Settings.h"

namespace fliptick {
bool validSettings(const Settings& s) {
    // Software bounds, not final phone UI ranges or hardware approval.
    for (uint16_t minutes : s.faceMinutes) {
        if (minutes < 1 || minutes > 1440) return false;
    }
    return s.screenOffSeconds >= 1 && s.screenOffSeconds <= 86400 &&
        s.maxPauseSeconds >= 1 && s.maxPauseSeconds <= 86400 &&
        s.alarmSeconds >= 1 && s.alarmSeconds <= 60 &&
        s.completionSeconds >= 1 && s.completionSeconds <= 300 &&
        s.soundVolume >= 1 && s.soundVolume <= 100;
}

RuntimeConfig runtimeConfig(const Settings& s, bool shortTimers) {
    RuntimeConfig c;
    for (unsigned i = 0; i < 4; ++i) c.faceDurationMs[i] = uint32_t(s.faceMinutes[i]) * 60000UL;
    c.screenOffMs = s.screenOffSeconds * 1000UL;
    c.maxPauseMs = s.maxPauseSeconds * 1000UL;
    c.alarmMs = uint32_t(s.alarmSeconds) * 1000UL;
    c.completionMs = uint32_t(s.completionSeconds) * 1000UL;
    c.alarmEnabled = s.alarmEnabled;
    if (shortTimers) {
        const uint32_t durations[4] = {10000, 15000, 20000, 30000};
        for (unsigned i = 0; i < 4; ++i) c.faceDurationMs[i] = durations[i];
        c.screenOffMs = 5000;
        c.maxPauseMs = 12000;
        c.settingsTimeoutMs = 15000;
        // Sound/completion and gesture timing retain their real durations.
    }
    return c;
}

bool sameSettings(const Settings& a, const Settings& b) {
    for (unsigned i = 0; i < 4; ++i) if (a.faceMinutes[i] != b.faceMinutes[i]) return false;
    return a.screenOffSeconds == b.screenOffSeconds && a.maxPauseSeconds == b.maxPauseSeconds &&
        a.alarmSeconds == b.alarmSeconds && a.completionSeconds == b.completionSeconds &&
        a.alarmEnabled == b.alarmEnabled && a.soundVolume == b.soundVolume;
}
} // namespace fliptick
