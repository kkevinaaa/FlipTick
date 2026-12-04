#pragma once
#include <stdint.h>
#ifndef FLIPTICK_LAB
#define FLIPTICK_LAB 0
#endif
#ifndef FLIPTICK_BUS_BENCH
#define FLIPTICK_BUS_BENCH 0
#endif

#ifndef FLIPTICK_OLED
#define FLIPTICK_OLED 0
#endif

#ifndef FLIPTICK_SHORT_TIMERS
#define FLIPTICK_SHORT_TIMERS 0
#endif
#ifndef FLIPTICK_CONSOLE_INPUT
#define FLIPTICK_CONSOLE_INPUT 0
#endif

namespace fliptick {
namespace build {
constexpr bool kShortTimers = FLIPTICK_SHORT_TIMERS != 0;
constexpr bool kConsoleInput = FLIPTICK_CONSOLE_INPUT != 0;
// Data-binding cadence only, not a claim of physical OLED frame rate.
constexpr uint32_t kUiModelPeriodMs = 50;
// 0 leaves the physical buzzer disabled until the three-beep pulse is measured.
constexpr uint16_t kAlarmPulseOnMs = 0;
constexpr uint8_t kAlarmBeepsPerSecond = 3;
static_assert(kAlarmBeepsPerSecond > 0 && kAlarmBeepsPerSecond <= 1000, "Invalid cadence");
static_assert(kAlarmPulseOnMs < 1000 / kAlarmBeepsPerSecond, "Pulse must leave a silent interval");
}
}
