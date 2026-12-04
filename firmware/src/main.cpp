#include <Arduino.h>
#include <esp_timer.h>
#include "app/Application.h"
#include "config/BuildConfig.h"
#include "input/ConsoleInput.h"
#include "ui/SerialUiBackend.h"

namespace {
fliptick::SerialUiBackend uiBackend;
fliptick::Application app(uiBackend);
fliptick::ConsoleInput console;
fliptick::TimeMs monotonicMs() {
    return static_cast<fliptick::TimeMs>(esp_timer_get_time()) / 1000;
}
}

void setup() {
    Serial.begin(115200);
    Serial.setTxTimeoutMs(0);
    app.begin(monotonicMs());
}

void loop() {
    fliptick::InputFrame input;
    if (fliptick::build::kConsoleInput) input = console.poll();
    // Future MotionInput and settings transport merge their events here.
    app.update(monotonicMs(), input);
}
