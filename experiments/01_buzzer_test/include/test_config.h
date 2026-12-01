#pragma once
#include <stdint.h>

// FlipTick V0.1 schematic assignment, not a claim of tested breadboard wiring.
constexpr uint8_t kBuzzerPin = 6;
constexpr uint8_t kPwmChannel = 0;
constexpr uint8_t kResolution = 8;
constexpr uint32_t kToneHz = 2000;
constexpr uint32_t kBurstMs = 500;
constexpr uint32_t kRestMs = 1000;
