#include <Arduino.h>
#include <esp_timer.h>
#include "app/Application.h"
#include "config/BuildConfig.h"
#include "input/ConsoleInput.h"
#if FLIPTICK_LAB
#include "lab/LabController.h"
#endif
#include "ui/SerialUiBackend.h"
#if FLIPTICK_OLED
#include "ui/OledUiBackend.h"
#endif

namespace {
#if FLIPTICK_OLED
fliptick::OledUiBackend uiBackend;
#else
fliptick::SerialUiBackend uiBackend;
#endif
fliptick::Application app(uiBackend);
#if FLIPTICK_LAB
fliptick::LabController lab(app, uiBackend);
#endif
fliptick::ConsoleInput console;
fliptick::TimeMs monotonicMs() {
    return static_cast<fliptick::TimeMs>(esp_timer_get_time()) / 1000;
}
}

void setup() {
    Serial.begin(115200);
    Serial.setTxTimeoutMs(0);
    app.begin(monotonicMs());
#if FLIPTICK_LAB
    lab.begin(monotonicMs());
#endif
}

void loop() {
#if FLIPTICK_LAB
    const auto now = monotonicMs();
    const auto input = lab.poll(now);
    app.update(now, input);
    lab.publish(monotonicMs());
    lab.maybeSleep(monotonicMs());
#else
    fliptick::InputFrame input;
    if (fliptick::build::kConsoleInput) input = console.poll();
    // Future MotionInput and settings transport merge their events here.
    const auto now = monotonicMs();
    // Explicit preview command only; never assume compile time is valid RTC time.
    if (console.takeClockDemo()) app.setRuntimeClock(1796385900LL, now); // 2026-12-04 12:05 UTC
    if (console.takeClockClear()) app.invalidateClock();
    app.update(now, input);
#endif
}
