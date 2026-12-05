#include "SerialUiBackend.h"
#include <Arduino.h>
#include <stdio.h>

namespace fliptick {
namespace {
const char* stateName(AppState state) {
    switch (state) {
        case AppState::Ready: return "Ready";
        case AppState::Countdown: return "Countdown";
        case AppState::Paused: return "Paused";
        case AppState::Alarm: return "Alarm";
        case AppState::Settings: return "Settings";
        case AppState::Cancelled: return "Cancelled";
        default: return "Clock";
    }
}
}
void SerialUiBackend::begin() {
    length_ = offset_ = 0;
    changed_ = true;
    lastReportAt_ = 0;
}
void SerialUiBackend::setPower(bool on) { on_ = on; changed_ = true; }
void SerialUiBackend::showPage(Page, Animation animation) {
    animation_ = animation;
    changed_ = true;
}
void SerialUiBackend::tick(TimeMs now) {
    if (!Serial) return;
    if (offset_ == length_ && (changed_ || now - lastReportAt_ >= 1000)) {
        const Snapshot& s = model_.device;
        const int n = snprintf(pending_, sizeof(pending_),
            "UI state=%s screen=%u face=%u active=%u remaining=%lu pause_ms=%lu "
            "progress=%u alarm=%u armed=%u clock_valid=%u epoch=%lld rev=%lu anim=%u rotation=%u ready_ms=%lu\n",
            stateName(s.state), unsigned(on_), unsigned(s.stableFace), unsigned(s.activeFace),
            static_cast<unsigned long>(model_.remainingSeconds), static_cast<unsigned long>(s.pauseElapsedMs),
            unsigned(model_.progressPermille), unsigned(s.alarmSoundActive), unsigned(s.shakeArmed),
            unsigned(model_.clock.valid), static_cast<long long>(model_.clock.epochSeconds),
            static_cast<unsigned long>(s.revision), unsigned(animation_), unsigned(s.rotation),
            static_cast<unsigned long>(s.readyRemainingMs));
        length_ = n <= 0 ? 0 : (size_t(n) < sizeof(pending_) ? size_t(n) : sizeof(pending_) - 1);
        offset_ = 0;
        lastReportAt_ = now;
        changed_ = false;
    }
    const int capacity = Serial.availableForWrite();
    if (capacity <= 0 || offset_ == length_) return;
    size_t count = length_ - offset_;
    if (count > size_t(capacity)) count = size_t(capacity);
    if (count > 64) count = 64;
    offset_ += Serial.write(reinterpret_cast<const uint8_t*>(pending_ + offset_), count);
}
}
