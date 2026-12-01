#pragma once
#include <stdint.h>

// User's 2026-12-01 successful wiring: module SDO/SDI -> GPIO4;
// module SCK/SCL -> GPIO5. These are GPIO numbers, not header indices.
constexpr uint8_t kSdaPin = 4;
constexpr uint8_t kSclPin = 5;
constexpr uint32_t kI2cHz = 100000;
constexpr uint8_t kAddress = 0x18;
constexpr uint8_t kWhoAmI = 0x11;
constexpr uint8_t kVersion = 0x28;
constexpr uint8_t kCtrl1 = 0x47; // 50 Hz, normal mode, XYZ enabled.
constexpr uint8_t kCtrl4 = 0x80; // BDU, little endian, +/-2g, no self-test.
constexpr uint32_t kPrintMs = 100;
// Datasheet v0.7 p19: signed raw word 0x4000 = +1g at +/-2g.
constexpr float kRawCountsPerG = 16384.0f;
