#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include "IntCapture.h"
#include "../config/BoardConfig.h"
#include <Arduino.h>
#include <driver/gpio.h>
#include <esp_timer.h>

namespace fliptick {
namespace {
portMUX_TYPE edgeMux = portMUX_INITIALIZER_UNLOCKED;
volatile uint32_t rises = 0, falls = 0;
volatile int64_t lastRise = 0, lastFall = 0;
void IRAM_ATTR edge() {
    const int level = gpio_get_level(gpio_num_t(board::kAccelerometerIntPin));
    const int64_t stamp = esp_timer_get_time();
    portENTER_CRITICAL_ISR(&edgeMux);
    if (level) { ++rises; lastRise = stamp; }
    else { ++falls; lastFall = stamp; }
    portEXIT_CRITICAL_ISR(&edgeMux);
}
}
void beginIntCapture() {
    pinMode(board::kAccelerometerIntPin, INPUT);
    resumeIntCapture();
}
void suspendIntCapture() {
    detachInterrupt(digitalPinToInterrupt(board::kAccelerometerIntPin));
}
void resumeIntCapture() {
    attachInterrupt(digitalPinToInterrupt(board::kAccelerometerIntPin), edge, CHANGE);
}
void publishIntCapture(JsonDocument& packet, bool physical, bool configured, unsigned thresholdMg) {
    packet["int1_configured"] = physical && configured;
    // Simulated/replayed XYZ must never be paired with physical GPIO evidence.
    if (!physical) return;
    uint32_t r, f; int64_t rt, ft, observed; int level;
    portENTER_CRITICAL(&edgeMux);
    r = rises; f = falls; rt = lastRise; ft = lastFall;
    level = gpio_get_level(gpio_num_t(board::kAccelerometerIntPin));
    observed = esp_timer_get_time();
    portEXIT_CRITICAL(&edgeMux);
    packet["int1_level"] = level;
    packet["int1_rise_count"] = r; packet["int1_fall_count"] = f;
    packet["int1_observed_us"] = observed;
    if (r) packet["int1_last_rise_us"] = rt;
    if (f) packet["int1_last_fall_us"] = ft;
    packet["int1_threshold_mg"] = thresholdMg;
    packet["int1_duration"] = kIntDuration;
    packet["int1_hpf_ctrl"] = kIntHpfControl;
    packet["int1_cfg"] = kIntMotionConfig;
    packet["int1_odr_hz"] = 50;
    packet["int1_latched"] = false;
}
}
#endif
