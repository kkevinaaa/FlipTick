#include <Arduino.h>
#include <Wire.h>
#include "test_config.h"

bool readRegister(uint8_t address, uint8_t reg, uint8_t &value) {
    Wire.beginTransmission(address);
    Wire.write(reg); // Register-address phase only; no configuration data write.
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom(uint16_t(address), size_t(1), true) != 1) return false;
    value = Wire.read();
    return true;
}
void help() {
    Serial.println("FlipTick SC7A20H identity test: GPIO4 SDA / GPIO5 SCL / 100kHz");
    Serial.println("s: probe 0x18/0x19, read WHO_AM_I and version; ?: help");
    Serial.println("No automatic scan or sensor configuration. Disconnect power before rewiring.");
}
void identify() {
    Serial.printf("Idle levels: SDA=%d SCL=%d (both should be 1)\n",
                  digitalRead(kSdaPin), digitalRead(kSclPin));
    if (!digitalRead(kSdaPin) || !digitalRead(kSclPin)) {
        Serial.println("BUS LOW: check wiring/pull-ups; no probe performed.");
        return;
    }
    for (uint8_t address : kAddresses) {
        Wire.beginTransmission(address);
        uint8_t result = Wire.endTransmission();
        Serial.printf("Address 0x%02X: status=%u\n", address, result);
        if (result != 0) continue;
        uint8_t id=0, version=0;
        if (!readRegister(address, kWhoAmI, id)) {
            Serial.println("WHO_AM_I read failed");
            continue;
        }
        Serial.printf("WHO_AM_I=0x%02X; expected 0x11 for SC7A20H\n", id);
        if (id == 0x11) {
            if (readRegister(address, kVersion, version))
                Serial.printf("Version register 0x70=0x%02X (record raw value)\n", version);
            else Serial.println("Version read failed");
        }
    }
}
void setup() {
    Serial.begin(115200);
    Wire.begin(kSdaPin, kSclPin, kI2cHz);
    Wire.setTimeOut(50);
    help();
}
void loop() {
    if (!Serial.available()) return;
    char c=char(Serial.read());
    if (c=='s' || c=='S') identify();
    else if (c=='?') help();
}
