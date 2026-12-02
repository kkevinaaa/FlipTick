// Breadboard diagnostic only; OLED profiles remain provisional until observed.
#include <Arduino.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <esp32-hal-i2c.h>
#include "test_config.h"

namespace {
U8G2_SSD1306_128X64_NONAME_F_HW_I2C mono(U8G2_R0, U8X8_PIN_NONE);
U8G2_SSD1327_MIDAS_128X128_F_HW_I2C gray(U8G2_R0, U8X8_PIN_NONE);
U8G2 *screen = nullptr;
uint8_t oledAddress = 0;
bool sensorReady = false, haveSample = false;
uint32_t sensorErrors = 0, oledErrors = 0, samples = 0, frames = 0;
uint32_t lastPoll = 0, lastSample = 0, maxGap = 0, lastFrame = 0, lastReport = 0;
float xyz[3] = {};

// Keep one Wire instance, fixed GPIO4/5 and 100 kHz. Count actual OLED writes;
// ACK to an address alone is not evidence of a successful refresh.
uint8_t oledBytes(u8x8_t *, uint8_t msg, uint8_t n, void *p) {
    switch (msg) {
    case U8X8_MSG_BYTE_INIT: return 1;
    case U8X8_MSG_BYTE_START_TRANSFER: Wire.beginTransmission(oledAddress); return 1;
    case U8X8_MSG_BYTE_SEND:
        if (Wire.write(static_cast<uint8_t *>(p), n) != n) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_END_TRANSFER:
        if (Wire.endTransmission() != 0) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_SET_DC: return 1;
    default: return 0;
    }
}
bool readReg(uint8_t reg, uint8_t *p, size_t n) {
    uint8_t start = n > 1 ? reg | 0x80 : reg;
    size_t got = 0;
    int err = i2cWriteReadNonStop(0, kAddress, &start, 1, p, n, 30, &got);
    if (err || got != n) { ++sensorErrors; return false; }
    return true;
}
bool writeChecked(uint8_t reg, uint8_t val) {
    uint8_t data[2] = {reg, val}, actual = 0;
    if (i2cWrite(0, kAddress, data, 2, 30)) { ++sensorErrors; return false; }
    if (!readReg(reg, &actual, 1)) return false;
    if (actual != val) { ++sensorErrors; return false; }
    return true;
}
bool initSensor() {
    haveSample = false;
    uint8_t id = 0, ver = 0, c0 = 0;
    if (!readReg(0x0f, &id, 1) || !readReg(0x70, &ver, 1)) return false;
    Serial.printf("IDENTITY,0x%02X,0x%02X\n", id, ver);
    if (id != kWhoAmI || ver != kVersion) return false;
    return writeChecked(0x20, 7) && readReg(0x1f, &c0, 1)
        && writeChecked(0x1f, c0 & ~0x73) && writeChecked(0x21, 0)
        && writeChecked(0x22, 0) && writeChecked(0x23, kCtrl4)
        && writeChecked(0x24, 0) && writeChecked(0x25, 0)
        && writeChecked(0x2e, 0) && writeChecked(0x20, kCtrl1);
}
bool ack(uint8_t address) {
    Wire.beginTransmission(address);
    return Wire.endTransmission() == 0;
}
void scan() {
    Serial.printf("BUS,SDA=%d,SCL=%d,100000Hz\n", digitalRead(kSdaPin), digitalRead(kSclPin));
    for (uint8_t a = 8; a < 0x78; ++a)
        if (ack(a)) Serial.printf("ACK,0x%02X\n", a);
    bool a = ack(0x3c), b = ack(0x3d);
    oledAddress = a != b ? (a ? 0x3c : 0x3d) : 0;
    Serial.printf("OLED_ADDRESS,0x%02X (0 means missing or ambiguous)\n", oledAddress);
}
void help() {
    Serial.println("s=scan (stops display); i=reinit sensor; 1=trial SSD1306 128x64;");
    Serial.println("2=trial SSD1327 MIDAS 128x128; 0=stop display; ?=help");
    Serial.println("Power-cycle before changing controller profile. No external SDA/SCL pullups added.");
    Serial.println("No controller is auto-identified. Screen stays uninitialized until 1 or 2.");
}
void startDisplay(char mode) {
    screen = nullptr;
    if (!oledAddress) { Serial.println("OLED_NOT_SELECTED: run s/check wiring"); return; }
    U8G2 *candidate = mode == '1' ? static_cast<U8G2 *>(&mono) : static_cast<U8G2 *>(&gray);
    candidate->setI2CAddress(oledAddress << 1);
    candidate->getU8x8()->byte_cb = oledBytes;
    uint32_t before = oledErrors;
    candidate->begin();
    candidate->setContrast(64);
    if (oledErrors != before) { Serial.println("OLED_INIT_WRITE_FAILED"); return; }
    screen = candidate;
    Serial.printf("TRIAL_PROFILE,%c (visual confirmation required)\n", mode);
}
void pollSensor() {
    uint32_t now = millis();
    if (!sensorReady || now - lastPoll < 10) return;
    lastPoll = now;
    uint8_t status = 0, data[6];
    if (!readReg(0x27, &status, 1) || !(status & 8)) return;
    if (!readReg(0x28, data, 6)) return;
    for (int i = 0; i < 3; ++i)
        xyz[i] = int16_t(uint16_t(data[2*i]) | uint16_t(data[2*i+1]) << 8) / kRawCountsPerG;
    if (haveSample) maxGap = max(maxGap, now - lastSample);
    haveSample = true; lastSample = now; ++samples;
}
void draw() {
    screen->clearBuffer();
    screen->setFont(u8g2_font_5x7_tf);
    screen->drawFrame(0, 0, screen->getDisplayWidth(), screen->getDisplayHeight());
    screen->setCursor(4, 10); screen->print(screen == &mono ? "SSD1306? 128x64" : "SSD1327? 128x128");
    char line[40];
    if (!haveSample || millis() - lastSample > 1000) {
        screen->drawStr(4, 23, "SENSOR MISSING/STALE");
    } else {
        snprintf(line, sizeof(line), "X%+.2f Y%+.2f", xyz[0], xyz[1]); screen->drawStr(4, 23, line);
        snprintf(line, sizeof(line), "Z%+.2f g", xyz[2]); screen->drawStr(4, 34, line);
    }
    snprintf(line, sizeof(line), "E S%lu D%lu", (unsigned long)sensorErrors, (unsigned long)oledErrors);
    screen->drawStr(4, 45, line);
    screen->drawBox(4 + frames % 110, 53, 7, 5);
    if (screen == &gray) screen->drawStr(4, 119, "BOTTOM 128 - trial");
    uint32_t before = oledErrors;
    screen->sendBuffer();
    if (before == oledErrors) ++frames;
    else { Serial.println("OLED_FRAME_FAILED: stopped; retry after checking wiring"); screen = nullptr; }
}
}
void setup() {
    Serial.begin(115200); Serial.setTxTimeoutMs(50);
    Wire.setBufferSize(256);
    Wire.begin(kSdaPin, kSclPin, kI2cHz); Wire.setTimeOut(30);
    delay(300);
    scan(); sensorReady = initSensor(); help();
}
void loop() {
    if (Serial.available()) {
        char c = Serial.read();
        if (c == 's') { screen = nullptr; scan(); }
        else if (c == 'i') sensorReady = initSensor();
        else if (c == '1' || c == '2') startDisplay(c);
        else if (c == '0') screen = nullptr;
        else if (c == '?') help();
    }
    pollSensor();
    uint32_t now = millis();
    if (screen && now - lastFrame >= 1000) { lastFrame = now; draw(); }
    if (now - lastReport >= 1000) {
        lastReport = now;
        Serial.printf("STAT,ms=%lu,ready=%d,samples=%lu,age_ms=%lu,max_gap_ms=%lu,XYZ=%.3f/%.3f/%.3f,sensor_errors=%lu,oled_errors=%lu,frames=%lu\n",
            (unsigned long)now, sensorReady, (unsigned long)samples,
            (unsigned long)(haveSample ? now-lastSample : UINT32_MAX), (unsigned long)maxGap,
            xyz[0], xyz[1], xyz[2], (unsigned long)sensorErrors, (unsigned long)oledErrors, (unsigned long)frames);
    }
    delay(1);
}
