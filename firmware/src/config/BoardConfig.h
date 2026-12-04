#pragma once
#include <stdint.h>

namespace fliptick {
namespace board {
// Verified SuperMini experiment wiring; product-PCB integration is still pending.
constexpr uint8_t kSdaPin = 4;
constexpr uint8_t kSclPin = 5;
constexpr uint8_t kAccelerometerAddress = 0x18;
constexpr uint8_t kAccelerometerIntPin = 1;
// Shared SC7A20H + OLED: 2026-12-04 lab_bus comparison, see experiment log.
constexpr uint32_t kI2cHz = 400000;
constexpr uint8_t kBuzzerPin = 6;
constexpr uint8_t kBuzzerChannel = 0;
constexpr uint8_t kBuzzerResolution = 8;
constexpr uint8_t kBuzzerDuty = 32;
constexpr uint32_t kBuzzerHz = 2000;
// OLED_BENCHMARK.md: SSD1306-compatible 128x64 at 0x3C, GPIO4/5.
constexpr uint8_t kOledAddress = 0x3C;
constexpr uint16_t kOledWidth = 128;
constexpr uint16_t kOledHeight = 64;
// Display-only benchmark also validated at 400kHz.
constexpr uint32_t kOledOnlyI2cHz = 400000;
constexpr uint8_t kOledContrast = 64; // Same as the display benchmark.
}
}
