#pragma once
#include <stdint.h>
// Current FlipTick schematic GPIO assignments, not module silk pin numbers.
constexpr uint8_t kSdaPin = 4;
constexpr uint8_t kSclPin = 5;
constexpr uint32_t kI2cHz = 100000;
constexpr uint8_t kAddresses[] = {0x18, 0x19};
constexpr uint8_t kWhoAmI = 0x0F;
constexpr uint8_t kVersion = 0x70;
