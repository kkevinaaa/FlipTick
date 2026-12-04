#pragma once
#include <stdint.h>

// GPIO numbers. CSB is tied to 3V3 for this I2C-only experiment.
constexpr uint8_t kCaptureSda = 4, kCaptureScl = 5;
constexpr uint8_t kInt1Pin = 1, kInt2Pin = 10;
constexpr uint8_t kCaptureAddress = 0x18;
constexpr uint32_t kCaptureBusHz = 100000;
constexpr uint32_t kPollPeriodUs = 1000; // Poll DRDY faster than 200 Hz ODR.
constexpr uint32_t kMaxTrialUs = 180000000; // Auto-stop after 3 minutes.
// +/-8g: signed, unshifted output word / 4096 = g (datasheet p19).
constexpr uint8_t kCaptureCtrl1 = 0x67;
constexpr uint8_t kCaptureCtrl4 = 0xA0; // BDU, little endian, +/-8g.
constexpr uint8_t kMotionCtrl2 = 0x21; // HPCF=10: 1 Hz at 200 Hz; HPIS1 only.
constexpr uint8_t kMotionCfg = 0x2A; // OR of absolute X/Y/Z high events, 3D.
constexpr uint8_t kMotionThreshold = 4; // 4*64 mg = 256 mg; exploratory only.
constexpr uint8_t kMotionDuration = 0; // Minimum duration; not final debounce.
