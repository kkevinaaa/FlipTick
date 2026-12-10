#pragma once
#include <ArduinoJson.h>
#include <stdint.h>

namespace fliptick {
// Lab diagnostics only; these thresholds are not accepted product wake settings.
constexpr uint8_t kIntHpfControl = 0x21; // HPIS1 only; XYZ output remains unfiltered.
constexpr uint8_t kIntMotionConfig = 0x2a; // Absolute X/Y/Z high events, OR.
constexpr uint8_t kIntThresholdSteps = 48; // +/-2g: 48 * 16mg = 768mg; table rejection priority.
constexpr uint8_t kIntDuration = 0;
void beginIntCapture();
void suspendIntCapture();
void resumeIntCapture();
void publishIntCapture(JsonDocument& packet, bool physical, bool configured, unsigned thresholdMg);
}
