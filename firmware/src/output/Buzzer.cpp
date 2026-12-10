#include "Buzzer.h"
#include "../config/BoardConfig.h"
#include "../config/BuildConfig.h"
#include <Arduino.h>

namespace fliptick {
void Buzzer::begin() {
    digitalWrite(board::kBuzzerPin, LOW);
    pinMode(board::kBuzzerPin, OUTPUT);
    if (ledcSetup(board::kBuzzerChannel, board::kBuzzerHz, board::kBuzzerResolution) <= 0) return;
    ledcWrite(board::kBuzzerChannel, 0);
    ledcAttachPin(board::kBuzzerPin, board::kBuzzerChannel);
    available_ = true;
}
void Buzzer::update(const Snapshot& s, uint8_t volume) {
    if (!available_) return;
    // Absolute phase skips missed pulses instead of replaying them late.
    const uint32_t phase = s.alarmElapsedMs % 1000;
    const bool requested = s.alarmSoundActive && (phase < build::kAlarmPulseOnMs ||
        (phase >= build::kAlarmSecondPulseMs && phase < build::kAlarmSecondPulseMs + build::kAlarmPulseOnMs));
    const uint8_t duty = requested ? (uint16_t(board::kBuzzerDuty) * min(volume,uint8_t(100)) + 99) / 100 : 0;
    if (requested == on_ && duty == duty_) return;
    if (requested && !on_) ++pulses_;
    on_ = requested;
    duty_ = duty;
    ledcWrite(board::kBuzzerChannel, duty_);
}
}
