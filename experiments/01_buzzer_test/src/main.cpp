#include <Arduino.h>
#include "test_config.h"

namespace {
uint32_t startedAt = 0;
uint32_t stoppedAt = 0;
bool sounding = false;

void stopBurst() {
    ledcWrite(kPwmChannel, 0);
    sounding = false;
    stoppedAt = millis();
}

void help() {
    Serial.println("FlipTick passive buzzer / external MOSFET / 3.3V test");
    Serial.println("Boot is silent. Fixed 2 kHz, 50% duty, GPIO6.");
    Serial.println("1 = one 500ms burst, x = stop, ? = help; 1s rest required.");
    Serial.println("Initial test: 100 ohm SERIES current limiter, flyback diode.");
}
}

void setup() {
    pinMode(kBuzzerPin, OUTPUT);
    digitalWrite(kBuzzerPin, LOW);
    ledcSetup(kPwmChannel, kToneHz, kResolution);
    ledcWrite(kPwmChannel, 0);
    ledcAttachPin(kBuzzerPin, kPwmChannel);
    Serial.begin(115200);
    stoppedAt = millis();
    help();
}

void loop() {
    if (sounding && uint32_t(millis() - startedAt) >= kBurstMs) stopBurst();
    // Read only one byte per iteration so queued input cannot delay shutoff.
    if (!Serial.available()) return;
    const char command = char(Serial.read());
    if (command == 'x' || command == 'X') {
        stopBurst();
    } else if (command == '1' && !sounding &&
               uint32_t(millis() - stoppedAt) >= kRestMs) {
        startedAt = millis();
        sounding = true;
        ledcWrite(kPwmChannel, 32);  // 50% of 256 steps; no continuous-tone command.
    } else if (command == '?' && !sounding) {
        help();
    }
}
