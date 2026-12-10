#pragma once
#include <Lifecycle.h>

namespace fliptick {

// Persist real units only; the seconds-scale debug overlay is never saved.
struct Settings {
    uint16_t faceMinutes[4] = {5, 10, 25, 60};
    uint32_t screenOffSeconds = 60;
    uint32_t maxPauseSeconds = 300;
    uint16_t alarmSeconds = 5;
    uint16_t completionSeconds = 5;
    bool alarmEnabled = true;
    uint8_t soundVolume = 100; // Relative level, 1..100; maximum PWM remains board-validated.
};

bool validSettings(const Settings& settings);
bool sameSettings(const Settings& a, const Settings& b);
RuntimeConfig runtimeConfig(const Settings& settings, bool shortTimers);

} // namespace fliptick
