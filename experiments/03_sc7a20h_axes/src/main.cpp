#include <Arduino.h>
#include <Wire.h>
#include <math.h>
#include "test_config.h"

namespace {
bool ready = false;
bool streaming = true;
uint32_t lastPoll = 0, lastPrint = 0, lastSample = 0, lastWarning = 0;

bool readBytes(uint8_t reg, uint8_t *data, size_t count) {
    Wire.beginTransmission(kAddress);
    Wire.write(count > 1 ? uint8_t(reg | 0x80) : reg);
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(uint16_t(kAddress), count, true) != count) return false;
    for (size_t i = 0; i < count; ++i) data[i] = Wire.read();
    return true;
}

bool writeChecked(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(kAddress);
    Wire.write(reg);
    Wire.write(value);
    if (Wire.endTransmission() != 0) return false;
    uint8_t actual = 0;
    if (!readBytes(reg, &actual, 1)) return false;
    Serial.printf("REG 0x%02X: wrote=0x%02X read=0x%02X\n", reg, value, actual);
    return actual == value;
}

void help() {
    Serial.printf("FlipTick SC7A20H XYZ: ready=%u streaming=%u addr=0x%02X\n",
                  ready, streaming, kAddress);
    Serial.println("SDA GPIO4 -> module SDO/SDI; SCL GPIO5 -> SCK/SCL");
    Serial.println("50Hz normal mode, +/-2g; display 10Hz in g. INT not tested.");
    Serial.println("s=start output, x=pause output, ?=help; reset retries init.");
}

bool initialize() {
    uint8_t id = 0, version = 0, ctrl0 = 0;
    if (!readBytes(0x0F, &id, 1) || !readBytes(0x70, &version, 1)) return false;
    Serial.printf("WHO_AM_I=0x%02X VERSION=0x%02X\n", id, version);
    if (id != kWhoAmI || version != kVersion) return false;
    // Only documented control registers. No reserved or calibration writes.
    if (!writeChecked(0x20, 0x07)) return false; // Power down while configuring.
    if (!readBytes(0x1F, &ctrl0, 1)) return false;
    // Clear OSR, DLPF high bit and HR; preserve undocumented bits.
    if (!writeChecked(0x1F, uint8_t(ctrl0 & ~0x73))) return false;
    if (!writeChecked(0x21, 0x00)) return false; // Keep gravity (no high-pass).
    if (!writeChecked(0x22, 0x00)) return false; // No INT1 routing.
    if (!writeChecked(0x23, kCtrl4)) return false;
    if (!writeChecked(0x24, 0x00)) return false; // FIFO disabled.
    if (!writeChecked(0x25, 0x00)) return false; // No INT2; CS pull-up enabled.
    if (!writeChecked(0x2E, 0x00)) return false; // FIFO bypass.
    return writeChecked(0x20, kCtrl1);
}

int32_t signedWord(uint8_t lo, uint8_t hi) {
    const uint32_t value = uint32_t(lo) | (uint32_t(hi) << 8);
    return value & 0x8000 ? int32_t(value) - 65536 : int32_t(value);
}
}

void setup() {
    Serial.begin(115200);
    Wire.begin(kSdaPin, kSclPin, kI2cHz);
    Wire.setTimeOut(50);
    delay(100); // Sensor power-up stabilization only.
    ready = initialize();
    lastSample = millis();
    if (!ready) Serial.println("INIT FAILED: check identity/wiring/register readback.");
    help();
}

void loop() {
    if (Serial.available()) {
        const char c = char(Serial.read());
        if (c == 'x' || c == 'X') { streaming = false; Serial.println("Output paused."); }
        else if (c == 's' || c == 'S') { streaming = true; help(); }
        else if (c == '?') help();
    }
    const uint32_t now = millis();
    if (!ready || uint32_t(now - lastPoll) < 5) return;
    lastPoll = now;
    uint8_t status = 0, data[6];
    if (!readBytes(0x27, &status, 1)) {
        if (uint32_t(now - lastWarning) >= 1000) {
            Serial.println("I2C status read failed."); lastWarning = now;
        }
        return;
    }
    if (!(status & 0x08)) {
        if (uint32_t(now - lastSample) >= 1000 && uint32_t(now - lastWarning) >= 1000) {
            Serial.printf("No fresh XYZ data; STATUS=0x%02X\n", status);
            lastWarning = now;
        }
        return;
    }
    if (!readBytes(0x28, data, 6)) {
        if (uint32_t(now - lastWarning) >= 1000) {
            Serial.println("I2C XYZ read failed."); lastWarning = now;
        }
        return;
    }
    lastSample = now;
    if (!streaming || uint32_t(now - lastPrint) < kPrintMs) return;
    lastPrint = now;
    const int32_t rx = signedWord(data[0], data[1]);
    const int32_t ry = signedWord(data[2], data[3]);
    const int32_t rz = signedWord(data[4], data[5]);
    const float x = rx / kRawCountsPerG, y = ry / kRawCountsPerG, z = rz / kRawCountsPerG;
    Serial.printf("t=%lu X=%+.3fg Y=%+.3fg Z=%+.3fg |a|=%.3fg raw=(%ld,%ld,%ld) status=0x%02X\n",
                  (unsigned long)now, x, y, z, sqrtf(x*x+y*y+z*z),
                  (long)rx, (long)ry, (long)rz, status);
}
