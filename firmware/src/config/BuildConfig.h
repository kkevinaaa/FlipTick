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
// MCU idle-to-sleep delay, independent of OLED timeout and timer duration.
constexpr uint32_t kCountdownSleepIdleSeconds = kShortTimers ? 5 : 300;
// Data-binding cadence only, not a claim of physical OLED frame rate.
constexpr uint32_t kUiModelPeriodMs = 50;
// Two 100ms bursts at 0ms and 250ms of each one-second alarm cycle.
constexpr uint16_t kAlarmPulseOnMs = 100;
constexpr uint16_t kAlarmSecondPulseMs = 250;
constexpr uint32_t kSoundNoticeMs = 1000;
static_assert(kAlarmPulseOnMs < kAlarmSecondPulseMs &&
    kAlarmSecondPulseMs + kAlarmPulseOnMs < 1000, "Pulse windows must not overlap");
}
}
