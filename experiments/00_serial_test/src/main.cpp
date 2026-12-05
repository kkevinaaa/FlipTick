#include <Arduino.h>
#include <esp_system.h>
#include <Wire.h>
#include <time.h>
#include "test_config.h"

uint32_t lastReportMs = 0;
uint32_t heartbeat = 0;
bool sensorReady = false;
bool toneActive = false;
uint32_t toneStarted = 0;
uint32_t lastToneEnded = 0;
int buttonRaw = HIGH, buttonStable = HIGH;
uint32_t buttonChanged = 0;
bool rtcTimeInput = false;
uint32_t rtcEpochInput = 0;
uint8_t rtcEpochDigits = 0;

bool readBytes(uint8_t address, uint8_t reg, uint8_t *data, size_t count) {
	Wire.beginTransmission(address);
	Wire.write(count > 1 && address == kSensorAddress ? uint8_t(reg | 0x80) : reg);
	if (Wire.endTransmission(false) != 0) return false;
	if (Wire.requestFrom(uint16_t(address), count, true) != count) return false;
	for (size_t i = 0; i < count; ++i) data[i] = Wire.read();
	return true;
}

bool writeChecked(uint8_t reg, uint8_t value) {
	Wire.beginTransmission(kSensorAddress);
	Wire.write(reg); Wire.write(value);
	if (Wire.endTransmission() != 0) return false;
	uint8_t actual = 0;
	return readBytes(kSensorAddress, reg, &actual, 1) && actual == value;
}

void reportRtc() {
	uint8_t r[10];
	if (!readBytes(kRtcAddress, 0, r, sizeof(r))) {
		Serial.println("RTC READ FAIL addr=0x68"); return;
	}
	Serial.printf("RTC ms=%lu raw=", static_cast<unsigned long>(millis()));
	for (uint8_t v : r) Serial.printf("%02X", v);
	Serial.printf(" OS=%u STOP=%u CAP12p5=%u PM=%u\n", (r[3] >> 7) & 1,
		(r[0] >> 5) & 1, (r[0] >> 7) & 1, r[2] >> 5);
}

bool writeRtc(uint8_t reg, const uint8_t *data, size_t count) {
	Wire.beginTransmission(kRtcAddress);
	Wire.write(reg); Wire.write(data, count);
	return Wire.endTransmission() == 0;
}

uint8_t bcd(uint8_t value) { return (value / 10) * 16 + value % 10; }

void setRtc(uint32_t epoch) {
	if (epoch < 1577836800UL || epoch > 4000000000UL) {
		Serial.println("RTC SET rejected: epoch outside diagnostic range"); return;
	}
	// Host supplies UTC epoch; this board stores Beijing wall time in RTC.
	time_t beijing = static_cast<time_t>(epoch) + 28800;
	struct tm calendar;
	gmtime_r(&beijing, &calendar);
	const uint8_t stopped = 0xA0, running = 0x80, power = 0xE0;
	const uint8_t values[] = {bcd(calendar.tm_sec), bcd(calendar.tm_min), bcd(calendar.tm_hour),
		bcd(calendar.tm_mday), uint8_t(calendar.tm_wday), bcd(calendar.tm_mon + 1), bcd(calendar.tm_year - 100)};
	// Explicit command only. 24h, 12.5pF, single VDD; clear OS by writing seconds.
	bool ok = writeRtc(0, &stopped, 1) && writeRtc(2, &power, 1) && writeRtc(3, values, sizeof(values));
	// Always attempt to release STOP, including after a partial write failure.
	ok = writeRtc(0, &running, 1) && ok;
	Serial.printf("RTC SET write_ok=%u utc_epoch=%lu storage=Asia/Shanghai\n", ok, static_cast<unsigned long>(epoch));
	reportRtc();
}

void probeSensor() {
	uint8_t id = 0, version = 0, ctrl0 = 0;
	sensorReady = false;
	Serial.printf("I2C idle SDA=%d SCL=%d\n", digitalRead(kSdaPin), digitalRead(kSclPin));
	if (!readBytes(kSensorAddress, 0x0F, &id, 1)) {
		Serial.println("SC7A20H no response at 0x18"); return;
	}
	const bool versionRead = readBytes(kSensorAddress, 0x70, &version, 1);
	Serial.printf("SC7A20H id=0x%02X expected=0x11 version=0x%02X read_ok=%u\n", id, version, versionRead);
	if (id != 0x11 || !versionRead || version != 0x28) return;
	// Existing 03_sc7a20h_axes settings: 50Hz, +/-2g, BDU, no interrupts/FIFO.
	if (!writeChecked(0x20, 0x07) || !readBytes(kSensorAddress, 0x1F, &ctrl0, 1)) return;
	sensorReady = writeChecked(0x1F, uint8_t(ctrl0 & ~0x73)) &&
		writeChecked(0x21, 0) && writeChecked(0x22, 0) && writeChecked(0x23, 0x80) &&
		writeChecked(0x24, 0) && writeChecked(0x25, 0) && writeChecked(0x2E, 0) && writeChecked(0x20, 0x47);
	Serial.printf("SC7A20H config_readback_ok=%u\n", sensorReady);
}

void stopTone() {
	ledcWrite(0, 0);
	toneActive = false;
	lastToneEnded = millis();
	Serial.println("BUZZER OFF");
}

void printIdentity() {
	Serial.printf("\nFlipTick PCB bring-up | build %s %s\n", __DATE__, __TIME__);
	Serial.printf("chip=%s revision=%u cores=%u cpu_mhz=%u\n",
		ESP.getChipModel(), ESP.getChipRevision(), ESP.getChipCores(), ESP.getCpuFreqMHz());
	Serial.printf("flash_bytes=%lu reset_reason=%d (1=power-on, 3=software, 7=watchdog, 9=brownout)\n",
		static_cast<unsigned long>(ESP.getFlashChipSize()), static_cast<int>(esp_reset_reason()));
	Serial.printf("buzzer_gpio=%u default OFF; LED_gpio=%u heartbeat\n",
		kBuzzerPin, kStatusLedPin);
	Serial.println("commands: ? identity, p ping, s sensor init, b 200ms beep, x stop; BOOT logs edges");
	Serial.println("RTC: r read only; t<10-digit UTC epoch><newline> explicitly configure and set Beijing time");
}

void setup() {
	// Preload the LOW latch before enabling output; PWM starts with zero duty.
	digitalWrite(kBuzzerPin, LOW);
	pinMode(kBuzzerPin, OUTPUT);
	digitalWrite(kStatusLedPin, LOW);
	pinMode(kStatusLedPin, OUTPUT);
	pinMode(kBootPin, INPUT_PULLUP);
	ledcSetup(0, 2000, 8);
	ledcAttachPin(kBuzzerPin, 0);
	ledcWrite(0, 0);
	Serial.begin(115200);
	Wire.begin(kSdaPin, kSclPin, 100000);
	Wire.setTimeOut(50);
}

void loop() {
	// Tone stops before any I2C work; no bus transactions while sounding.
	if (toneActive && millis() - toneStarted >= 200) stopTone();
	const int raw = digitalRead(kBootPin);
	if (raw != buttonRaw) { buttonRaw = raw; buttonChanged = millis(); }
	if (raw != buttonStable && millis() - buttonChanged >= 30) {
		buttonStable = raw;
		Serial.printf("BOOT %s uptime_ms=%lu\n", raw == LOW ? "PRESSED" : "RELEASED", static_cast<unsigned long>(millis()));
	}
	while (Serial.available()) {
		const char command = Serial.read();
		if (rtcTimeInput) {
			if (command >= '0' && command <= '9' && rtcEpochDigits < 10) {
				rtcEpochInput = rtcEpochInput * 10 + (command - '0'); ++rtcEpochDigits;
			} else {
				if (command == '\n' && rtcEpochDigits == 10 && !toneActive) setRtc(rtcEpochInput);
				else Serial.println("RTC SET rejected: use t followed by 10 digits and newline");
				rtcTimeInput = false;
			}
			continue;
		}
		if (command == 't') { rtcTimeInput = true; rtcEpochInput = 0; rtcEpochDigits = 0; }
		if (command == 'r' && !toneActive) reportRtc();
		if (command == '?') printIdentity();
		if (command == 'p') Serial.println("PONG FlipTick");
		if (command == 's' && !toneActive) probeSensor();
		if (command == 'x') stopTone();
		if (command == 'b' && !toneActive && millis() - lastToneEnded >= 1000) {
			toneStarted = millis(); toneActive = true;
			ledcWrite(0, 32);
			Serial.println("BUZZER ON 2000Hz duty=32/256 duration=200ms");
		}
	}
	const uint32_t now = millis();
	if (!toneActive && now - lastReportMs >= 1000) {
		lastReportMs = now;
		++heartbeat;
		digitalWrite(kStatusLedPin, (heartbeat & 1U) ? HIGH : LOW);
		if (heartbeat == 1 || heartbeat % 10 == 0) printIdentity();
		if (heartbeat == 1) probeSensor();
		Serial.printf("alive=%lu uptime_ms=%lu heap_bytes=%lu buzzer=OFF\n",
			static_cast<unsigned long>(heartbeat), static_cast<unsigned long>(now),
			static_cast<unsigned long>(ESP.getFreeHeap()));
		Serial.printf("BOOT=%d LED=%d sensor_ready=%u\n", buttonStable, digitalRead(kStatusLedPin), sensorReady);
		reportRtc();
		if (sensorReady) {
			uint8_t data[6], status = 0;
			if (readBytes(kSensorAddress, 0x27, &status, 1) && (status & 8) && readBytes(kSensorAddress, 0x28, data, 6)) {
				const int16_t x = int16_t(uint16_t(data[0]) | uint16_t(data[1]) << 8);
				const int16_t y = int16_t(uint16_t(data[2]) | uint16_t(data[3]) << 8);
				const int16_t z = int16_t(uint16_t(data[4]) | uint16_t(data[5]) << 8);
				Serial.printf("XYZ_g=%+.3f,%+.3f,%+.3f status=0x%02X\n", x/16384.0f, y/16384.0f, z/16384.0f, status);
			} else Serial.println("XYZ no fresh data or I2C read failed");
		}
	}
}
