// Isolated wakeup experiment. Delays and RAM report replay are diagnostic only.
#include <Arduino.h>
#include <Wire.h>
#include <esp32-hal-i2c.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <driver/gpio.h>
#include <hal/usb_serial_jtag_ll.h>
#include <Preferences.h>
#include "capture_config.h"

namespace {
String report;
uint32_t trial = 0, errors = 0;
bool configured = false;
bool liveOutput = true;
void logLine(const String &s) { report += s + "\n"; if (liveOutput) Serial.println(s); }
bool rd(uint8_t reg, uint8_t *p, size_t n) {
    uint8_t addr = n > 1 ? reg | 0x80 : reg;
    size_t got = 0;
    int e = i2cWriteReadNonStop(0, kCaptureAddress, &addr, 1, p, n, 20, &got);
    if (e || got != n) {
        ++errors;
        logLine("I2C_ERROR," + String(reg) + "," + String(e) + "," + String(got));
        return false;
    }
    return true;
}
bool wr(uint8_t reg, uint8_t val) {
    uint8_t data[2] = {reg, val}, actual = 0;
    int e = i2cWrite(0, kCaptureAddress, data, 2, 20);
    if (e) { ++errors; logLine("WRITE_ERROR," + String(reg) + "," + String(e)); return false; }
    bool ok = rd(reg, &actual, 1) && actual == val;
    if (!ok) logLine("CONFIG_MISMATCH," + String(reg) + "," + String(actual));
    return ok;
}
bool configure() {
    uint8_t id = 0, ver = 0, c0 = 0;
    if (!rd(0x0f, &id, 1) || !rd(0x70, &ver, 1)) return false;
    logLine("IDENTITY," + String(id) + "," + String(ver));
    if (id != 0x11 || ver != 0x28) return false;
    if (!wr(0x20, 7) || !rd(0x1f, &c0, 1) || !wr(0x1f, c0 & ~0x73)) return false;
    if (!wr(0x22, 0) || !wr(0x25, 0) || !wr(0x23, kCaptureCtrl4)
        || !wr(0x24, 0) || !wr(0x2e, 0) || !wr(0x34, 0) || !wr(0x38, 0)
        || !wr(0x21, kMotionCtrl2) || !wr(0x30, kMotionCfg)
        || !wr(0x32, kMotionThreshold) || !wr(0x33, kMotionDuration)
        || !wr(0x22, 0x40) || !wr(0x20, kCaptureCtrl1)) return false;
    delay(1000);
    return true;
}
void xyz(const char *label) {
    uint8_t p[6] = {};
    bool ok = rd(0x28, p, 6);
    int16_t x = int16_t(uint16_t(p[0]) | uint16_t(p[1]) << 8);
    int16_t y = int16_t(uint16_t(p[2]) | uint16_t(p[3]) << 8);
    int16_t z = int16_t(uint16_t(p[4]) | uint16_t(p[5]) << 8);
    logLine(String(label) + "," + String(ok) + "," + String(x) + "," + String(y) + "," + String(z));
}
bool quiet() {
    // Bound the re-arm wait; a held HIGH must not masquerade as a new wakeup.
    uint32_t start = millis(), lowSince = start;
    while (millis() - start < 2000) {
        if (digitalRead(kInt1Pin)) lowSince = millis();
        if (millis() - lowSince >= 200) return true;
        delay(2);
    }
    return false;
}
void run(char mode) {
    report = ""; errors = 0; ++trial;
    logLine("BEGIN," + String(trial) + "," + String(mode));
    if (!configured) configured = configure();
    if (!configured) { logLine("END,CONFIG_FAILED"); return; }
    // g/e: automated REAL GPIO wake from sensor DRDY; e then sleeps to the
    // original 8-second deadline. No host-generated electrical stimulus.
    const bool drdy = mode == 'g' || mode == 'e';
    const bool deadlineTest = mode == 'd' || mode == 'e';
    bool motion = mode != 't';
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
    gpio_wakeup_disable(gpio_num_t(kInt1Pin));
    esp_err_t e = ESP_OK;
    if (motion) {
        e = gpio_wakeup_enable(gpio_num_t(kInt1Pin), GPIO_INTR_HIGH_LEVEL);
        if (e == ESP_OK) e = esp_sleep_enable_gpio_wakeup();
    }
    if (e != ESP_OK) { logLine("END,WAKE_CONFIG_FAILED," + String(e)); return; }
    if (!quiet()) { logLine("END,PIN_NOT_QUIET"); return; }
    xyz("BEFORE");
    logLine("ARM," + String(trial) + "," + String(mode) + "," + String(deadlineTest ? 8000 : 5000));
    Serial.flush(); delay(300); // Host cue: perform gesture one second after ARM.
    liveOutput = false;
    // Present a real USB detach to Windows BEFORE clock gating the peripheral.
    USB_SERIAL_JTAG.conf0.pad_pull_override = 1;
    USB_SERIAL_JTAG.conf0.dp_pullup = 0;
    USB_SERIAL_JTAG.conf0.dp_pulldown = 1;
    USB_SERIAL_JTAG.conf0.dm_pullup = 0;
    USB_SERIAL_JTAG.conf0.dm_pulldown = 1;
    int64_t started = esp_timer_get_time();
    int64_t deadline = started + (deadlineTest ? 8000000 : 5000000);
    if (drdy) {
        // Start slow conversions only AFTER USB detach. A new conversion about
        // 0.64s later asserts real INT1, held until XYZ is read after wake.
        uint8_t discarded[6] = {};
        const bool ok = wr(0x20,7) && rd(0x28,discarded,6) &&
            wr(0x22,0x10) && wr(0x20,0x17);
        logLine(String("DRDY_CONFIG,") + String(ok) + ",ODR_1_56HZ_INT1_GPIO1");
        // First conversion after power-up may complete almost immediately.
        // Drain it while awake so this test waits asleep for a LATER conversion.
        const int64_t primeStarted = esp_timer_get_time();
        while (ok && !digitalRead(kInt1Pin) && esp_timer_get_time()-primeStarted<1000000) delay(1);
        const bool primed = ok && digitalRead(kInt1Pin) && rd(0x28,discarded,6);
        logLine(String("DRDY_PRIMED,") + String(primed));
        if (!primed) { esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_GPIO); }
    }
    uint32_t wakes = 0;
    do {
        int64_t remaining = deadline - esp_timer_get_time();
        if (remaining <= 0) break;
        int before = digitalRead(kInt1Pin);
        if (motion && before) { logLine("SKIP,HIGH_BEFORE_SLEEP"); break; }
        e = esp_sleep_enable_timer_wakeup(uint64_t(remaining));
        if (e != ESP_OK) { logLine("TIMER_CONFIG_FAILED," + String(e)); break; }
        int64_t enter = esp_timer_get_time();
        esp_err_t result = esp_light_sleep_start();
        int64_t exit = esp_timer_get_time();
        int cause = int(esp_sleep_get_wakeup_cause());
        int pin = digitalRead(kInt1Pin);
        char line[220];
        snprintf(line, sizeof(line), "WAKE,%lu,%lu,%d,%d,%lld,%lld,%d,%d",
            (unsigned long)trial, (unsigned long)++wakes, int(result), cause,
            (long long)(exit-enter), (long long)(exit-started), before, pin);
        logLine(line);
        xyz("AFTER");
        uint8_t src = 0;
        bool srcOk = rd(0x31, &src, 1);
        logLine("SOURCE," + String(srcOk) + "," + String(src));
        if (drdy) {
            // Prevent repeated new-data interrupts from masking timer deadline.
            if (!wr(0x22,0)) { logLine("SKIP,DRDY_DISABLE_FAILED"); break; }
        }
        if (result != ESP_OK || !deadlineTest || cause == ESP_SLEEP_WAKEUP_TIMER) break;
        delay(300); // Brief application work; deadline is never restarted.
        if (!quiet()) { logLine("SKIP,REARM_NOT_QUIET"); break; }
    } while (wakes < 12);
    int64_t elapsed = esp_timer_get_time() - started;
    if (deadlineTest) logLine("DEADLINE," + String((long)(elapsed / 1000)) + "," + String(elapsed >= 8000000));
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
    gpio_wakeup_disable(gpio_num_t(kInt1Pin));
    // Clear a potentially stale BDU sample, then read again after fresh conversions.
    if (drdy) wr(0x20,kCaptureCtrl1); // Restore 200Hz before the fresh-data check.
    delay(30); xyz("FRESH");
    logLine("END," + String(trial) + "," + String(errors));
    // Persist once per diagnostic trial, outside the measured interval, so a
    // required USB power cycle cannot erase the evidence. Not production logic.
    Preferences saved;
    if (saved.begin("sleep-test", false)) {
        saved.putString("report", report);
        saved.end();
    }
    delay(150);
    usb_serial_jtag_ll_enable_pad(true);
    USB_SERIAL_JTAG.conf0.dp_pulldown = 0;
    USB_SERIAL_JTAG.conf0.dm_pulldown = 0;
    USB_SERIAL_JTAG.conf0.dp_pullup = 1;
    USB_SERIAL_JTAG.conf0.pad_pull_override = 0;
    liveOutput = true;
    if (drdy) configured = false; // Next trial restores original motion setup.
}
}
void setup() {
    Serial.begin(115200); Serial.setTxTimeoutMs(100);
    report.reserve(6000);
    pinMode(kInt1Pin, INPUT_PULLDOWN);
    Wire.begin(kCaptureSda, kCaptureScl, kCaptureBusHz); Wire.setTimeOut(20);
    delay(500); Serial.println("READY,sc7_light_sleep_v1");
}
void loop() {
    if (Serial.available()) {
        char c = Serial.read();
        if (c == '?') { Serial.println("REPORT_BEGIN"); Serial.print(report); Serial.println("REPORT_END"); }
        else if (c == 'p') {
            Preferences saved;
            if (saved.begin("sleep-test", true)) {
                Serial.println("PERSISTED_BEGIN"); Serial.print(saved.getString("report", ""));
                Serial.println("PERSISTED_END"); saved.end();
            }
        }
        else if (c == 'i') { report=""; configured=configure(); logLine(configured ? "CONFIG,OK" : "CONFIG,FAIL"); }
        else if (c == 't' || c == 'b' || c == 'd' || c == 'g' || c == 'e') run(c);
    }
    delay(2);
}
