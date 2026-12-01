#include <Arduino.h>
#include <Wire.h>
#include "capture_config.h"

namespace {
struct Edge { uint32_t us; uint8_t pin, level; };
constexpr uint16_t kQueueSize = 256;
Edge edges[kQueueSize];
volatile uint16_t head = 0, tail = 0;
volatile uint32_t lostEdges = 0, rises1 = 0, rises2 = 0;
volatile bool capturing = false;
uint32_t originUs = 0, trial = 0, seq = 0, errors = 0, lastPoll = 0;
bool ready = false;
bool routeTest = false;
portMUX_TYPE edgeMux = portMUX_INITIALIZER_UNLOCKED;

void IRAM_ATTR recordEdge(uint8_t pin) {
    const uint32_t now = micros();
    const uint8_t level = digitalRead(pin);
    portENTER_CRITICAL_ISR(&edgeMux);
    if (capturing) {
        if (level) { if (pin == kInt1Pin) ++rises1; else ++rises2; }
        const uint16_t next = (head + 1) % kQueueSize;
        if (next == tail) ++lostEdges;
        else { edges[head] = {now - originUs, pin, level}; head = next; }
    }
    portEXIT_CRITICAL_ISR(&edgeMux);
}
void IRAM_ATTR irq1() { recordEdge(kInt1Pin); }
void IRAM_ATTR irq2() { recordEdge(kInt2Pin); }

bool readBytes(uint8_t reg, uint8_t *out, size_t count) {
    Wire.beginTransmission(kCaptureAddress);
    Wire.write(count > 1 ? uint8_t(reg | 0x80) : reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(uint16_t(kCaptureAddress), count, true) != count) return false;
    for (size_t i = 0; i < count; ++i) out[i] = Wire.read();
    return true;
}
bool writeChecked(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(kCaptureAddress); Wire.write(reg); Wire.write(value);
    const uint8_t result = Wire.endTransmission();
    if (result != 0) { Serial.printf("#REG_FAIL,%u,write,%u\n", reg, result); return false; }
    uint8_t actual = 0;
    if (!readBytes(reg, &actual, 1)) { Serial.printf("#REG_FAIL,%u,read\n", reg); return false; }
    Serial.printf("#REG,%u,%u,%u\n", reg, value, actual);
    return actual == value;
}
bool initialize() {
    uint8_t id = 0, version = 0, ctrl0 = 0;
    Serial.printf("#BUS,%d,%d\n", digitalRead(kCaptureSda), digitalRead(kCaptureScl));
    if (!readBytes(0x0F, &id, 1) || !readBytes(0x70, &version, 1)) {
        Serial.println("#INIT_FAILED,identity_read"); return false;
    }
    Serial.printf("#IDENTITY,%u,%u\n", id, version);
    if (id != 0x11 || version != 0x28) return false;
    if (!writeChecked(0x20, 0x07) || !readBytes(0x1F, &ctrl0, 1)) return false;
    if (!writeChecked(0x1F, uint8_t(ctrl0 & ~0x73))) return false;
    // No reserved/calibration registers are written. Disable routes during setup.
    if (!writeChecked(0x22, 0) || !writeChecked(0x25, 0)) return false;
    if (!writeChecked(0x23, kCaptureCtrl4) || !writeChecked(0x24, 0)) return false;
    if (!writeChecked(0x2E, 0) || !writeChecked(0x34, 0) || !writeChecked(0x38, 0)) return false;
    if (!writeChecked(0x21, kMotionCtrl2)) return false; // Raw XYZ retains gravity.
    if (!writeChecked(0x30, kMotionCfg) || !writeChecked(0x32, kMotionThreshold)
        || !writeChecked(0x33, kMotionDuration)) return false;
    // Same AOI1 event -> BOTH outputs. Active high, push-pull, non-latched.
    if (!writeChecked(0x22, 0x40) || !writeChecked(0x25, 0x40)) return false;
    return writeChecked(0x20, kCaptureCtrl1);
}
void metadata() {
    Serial.printf("#META,{\"schema\":1,\"ready\":%u,\"odr_hz\":200,\"range_g\":8,"
        "\"counts_per_g\":4096,\"hpf_hz\":1,\"threshold_g\":0.256,"
        "\"aoi_cfg\":42,\"duration\":0,\"int1_gpio\":1,\"int2_gpio\":10,"
        "\"routing\":\"AOI1_to_both\",\"latched\":false,\"active_high\":true}\n", ready);
    Serial.printf("#STATUS,%u,%u,%d,%d\n", ready, capturing,
        digitalRead(kInt1Pin), digitalRead(kInt2Pin));
}
void drainEdges() {
    for (uint16_t n = 0; n < kQueueSize; ++n) {
        Edge e{}; bool found;
        portENTER_CRITICAL(&edgeMux);
        found = tail != head;
        if (found) { e = edges[tail]; tail = (tail + 1) % kQueueSize; }
        portEXIT_CRITICAL(&edgeMux);
        if (!found) break;
        Serial.printf("E,%lu,%lu,%u,%u\n", (unsigned long)trial,
                      (unsigned long)e.us, e.pin, e.level);
    }
}
void beginTrial() {
    if (!ready || capturing) { Serial.println("#ERROR,not_ready_or_busy"); return; }
    ++trial; seq = errors = 0;
    portENTER_CRITICAL(&edgeMux);
    head = tail = 0; lostEdges = rises1 = rises2 = 0;
    originUs = micros(); capturing = true;
    portEXIT_CRITICAL(&edgeMux);
    lastPoll = micros();
    Serial.printf("#BEGIN,%lu,%d,%d\n", (unsigned long)trial,
                  digitalRead(kInt1Pin), digitalRead(kInt2Pin));
}
void endTrial(const char *reason) {
    if (!capturing) { Serial.println("#IDLE"); return; }
    portENTER_CRITICAL(&edgeMux);
    capturing = false;
    const uint32_t duration = micros() - originUs;
    const uint32_t lost = lostEdges, r1 = rises1, r2 = rises2;
    portEXIT_CRITICAL(&edgeMux);
    drainEdges();
    Serial.printf("#END,%lu,%lu,%lu,%lu,%lu,%lu,%lu,%s\n",
        (unsigned long)trial, (unsigned long)duration, (unsigned long)seq,
        (unsigned long)errors, (unsigned long)lost, (unsigned long)r1,
        (unsigned long)r2, reason);
}
int32_t signedWord(uint8_t lo, uint8_t hi) {
    const uint32_t value = uint32_t(lo) | (uint32_t(hi) << 8);
    return value & 0x8000 ? int32_t(value) - 65536 : int32_t(value);
}
}

void setup() {
    Serial.begin(115200);
    pinMode(kInt1Pin, INPUT_PULLDOWN); pinMode(kInt2Pin, INPUT_PULLDOWN);
    Wire.begin(kCaptureSda, kCaptureScl, kCaptureBusHz); Wire.setTimeOut(20);
    delay(100);
    ready = initialize();
    attachInterrupt(digitalPinToInterrupt(kInt1Pin), irq1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(kInt2Pin), irq2, CHANGE);
    metadata();
}
void loop() {
    while (Serial.available()) {
        const char cmd = Serial.read();
        if (cmd == '?') metadata();
        else if (cmd == 'i' && !capturing && !routeTest) { ready = initialize(); metadata(); }
        else if (cmd == 'b') beginTrial();
        else if (cmd == 'e') endTrial("manual");
        else if (cmd == 't' && ready && !capturing && !routeTest) {
            // Diagnostic only: DRDY exercises both physical wires without needing motion.
            ready = writeChecked(0x22, 0x10) && writeChecked(0x25, 0x08);
            if (ready) { routeTest = true; beginTrial(); }
            else Serial.println("#ERROR,route_test_config");
        }
    }
    if (!ready) return;
    drainEdges();
    if (routeTest && (!capturing || uint32_t(micros() - originUs) >= 1000000)) {
        endTrial("route_test");
        ready = writeChecked(0x22, 0x40) && writeChecked(0x25, 0x40);
        routeTest = false;
        Serial.printf("#ROUTE_RESTORED,%u\n", ready);
    }
    if (capturing && uint32_t(micros() - originUs) >= kMaxTrialUs) endTrial("timeout");
    const uint32_t now = micros();
    if (uint32_t(now - lastPoll) < kPollPeriodUs) return;
    lastPoll = now;
    uint8_t status = 0, data[6], source = 0;
    bool ok = readBytes(0x27, &status, 1);
    if (ok && !(status & 8)) return;
    if (ok) ok = readBytes(0x28, data, 6) && readBytes(0x31, &source, 1);
    if (!capturing) return; // Keep draining BDU/data even between trials.
    if (!ok) {
        ++errors; Serial.printf("F,%lu,%lu,I2C\n", (unsigned long)trial,
                                (unsigned long)(now - originUs)); return;
    }
    uint32_t r1, r2, lost;
    portENTER_CRITICAL(&edgeMux); r1 = rises1; r2 = rises2; lost = lostEdges;
    portEXIT_CRITICAL(&edgeMux);
    Serial.printf("S,%lu,%lu,%lu,%lu,%ld,%ld,%ld,%u,%u,%d,%d,%lu,%lu,%lu\n",
        (unsigned long)trial, (unsigned long)seq++, (unsigned long)(now - originUs),
        (unsigned long)(micros() - now), (long)signedWord(data[0], data[1]),
        (long)signedWord(data[2], data[3]), (long)signedWord(data[4], data[5]),
        status, source, digitalRead(kInt1Pin), digitalRead(kInt2Pin),
        (unsigned long)r1, (unsigned long)r2, (unsigned long)lost);
}
