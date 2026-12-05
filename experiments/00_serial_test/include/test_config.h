#pragma once
#include <stdint.h>

// docs/hardware_design.md: Q2 gate via R15; LED1 anode via R23.
constexpr uint8_t kBuzzerPin = 6;
constexpr uint8_t kStatusLedPin = 10;
constexpr uint8_t kBootPin = 9;
constexpr uint8_t kSdaPin = 4;
constexpr uint8_t kSclPin = 5;
constexpr uint8_t kSensorAddress = 0x18;
constexpr uint8_t kRtcAddress = 0x68;
