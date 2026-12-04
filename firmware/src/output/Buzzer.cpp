#include "Buzzer.h"
#include "../config/BoardConfig.h"
#include "../config/BuildConfig.h"
#include <Arduino.h>

namespace fliptick {
void Buzzer::begin() {
    // The known 500ms diagnostic burst is not a validated three-beep pulse.
    // No GPIO/PWM attachment until the pulse width is explicitly configured.
    if (build::kAlarmPulseOnMs == 0) return;
    pinMode(board::kBuzzerPin, OUTPUT);
    digitalWrite(board::kBuzzerPin, LOW);
    if (ledcSetup(board::kBuzzerChannel, board::kBuzzerHz, board::kBuzzerResolution) <= 0) return;
    ledcWrite(board::kBuzzerChannel, 0);
    ledcAttachPin(board::kBuzzerPin, board::kBuzzerChannel);
    available_ = true;
}
void Buzzer::update(const Snapshot& s) {
    if (!available_) return;
    // Absolute phase skips missed pulses instead of replaying them late.
    const uint32_t phase = uint32_t((uint64_t(s.alarmElapsedMs) * build::kAlarmBeepsPerSecond) % 1000);
    const bool requested = s.alarmSoundActive && phase <
        uint32_t(build::kAlarmPulseOnMs) * build::kAlarmBeepsPerSecond;
    if (requested == on_) return;
    on_ = requested;
    ledcWrite(board::kBuzzerChannel, on_ ? board::kBuzzerDuty : 0);
}
}
