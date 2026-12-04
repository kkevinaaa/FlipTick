#pragma once
#include <stdint.h>

namespace fliptick {
namespace board {
// Verified SuperMini experiment wiring; product-PCB integration is still pending.
constexpr uint8_t kSdaPin = 4;
constexpr uint8_t kSclPin = 5;
constexpr uint8_t kAccelerometerAddress = 0x18;
constexpr uint8_t kAccelerometerIntPin = 1;
constexpr uint32_t kI2cHz = 100000;
constexpr uint8_t kBuzzerPin = 6;
constexpr uint8_t kBuzzerChannel = 0;
constexpr uint8_t kBuzzerResolution = 8;
constexpr uint8_t kBuzzerDuty = 32;
constexpr uint32_t kBuzzerHz = 2000;
// No guessed OLED address, resolution, controller setup or face mapping here.
}
}
