#pragma once
#include <stdint.h>
// Proposed replacement-module wiring; user must connect before upload/run.
constexpr uint8_t kMpuSda=4, kMpuScl=5, kMpuInt=1;
constexpr uint8_t kMpuAddress=0x68; // AD0 -> GND
constexpr uint32_t kMpuBusHz=100000;
constexpr float kMpuCountsPerG=4096.0f; // +/-8g
