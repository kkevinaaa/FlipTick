#include "OledUiBackend.h"
#if FLIPTICK_OLED
#include "../config/BoardConfig.h"
#include <Wire.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

namespace fliptick {
namespace {
uint32_t oledErrors = 0;
uint8_t checkedBytes(u8x8_t*, uint8_t message, uint8_t count, void* data) {
    switch (message) {
    case U8X8_MSG_BYTE_INIT: return 1;
    case U8X8_MSG_BYTE_START_TRANSFER: Wire.beginTransmission(board::kOledAddress); return 1;
    case U8X8_MSG_BYTE_SEND:
        if (Wire.write(static_cast<uint8_t*>(data), count) != count) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_END_TRANSFER:
        if (Wire.endTransmission() != 0) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_SET_DC: return 1;
    default: return 0;
    }
}
}
uint32_t OledUiBackend::errors() const { return oledErrors; }
void OledUiBackend::begin() {
    diagnostics_.begin();
    display_.setI2CAddress(board::kOledAddress << 1);
    display_.setBusClock(board::kOledOnlyI2cHz);
    Wire.begin(board::kSdaPin, board::kSclPin, FLIPTICK_LAB ? board::kI2cHz : board::kOledOnlyI2cHz);
    Wire.setTimeOut(30);
    Wire.beginTransmission(board::kOledAddress);
    available_ = Wire.endTransmission() == 0;
    if (!available_) {
        Serial.println("OLED missing at 0x3C; serial diagnostics remain available.");
        return;
    }
    // Set pins on the U8g2 HW-I2C adapter so begin() preserves verified wiring.
    display_.getU8x8()->pins[U8X8_PIN_I2C_CLOCK] = board::kSclPin;
    display_.getU8x8()->pins[U8X8_PIN_I2C_DATA] = board::kSdaPin;
    display_.getU8x8()->byte_cb = checkedBytes;
    display_.begin();
    display_.setContrast(board::kOledContrast);
    display_.setPowerSave(1);
    Serial.println("OLED UI ready: h/v/j/k rotation, t demo clock, n unset clock; 1-4 faces, u pause, z then s cancel.");
}

void OledUiBackend::setPower(bool on) {
    diagnostics_.setPower(on);
    powered_ = on;
    dirty_ = true;
    if (!on && available_) {
        display_.setPowerSave(1);
        visible_ = false;
    }
    // tick() writes the current buffer before making it visible.
}
void OledUiBackend::showPage(Page page, Animation animation) {
    diagnostics_.showPage(page, animation);
    dirty_ = true; // Static transitions only in this version.
}
void OledUiBackend::updateModel(const UiModel& model) {
    model_ = model;
    diagnostics_.updateModel(model);
}
void OledUiBackend::centered(const char* text, int baseline) {
    display_.drawStr((int(display_.getDisplayWidth()) - display_.getStrWidth(text)) / 2, baseline, text);
}
void OledUiBackend::timeText(const char* first, const char* second, int baseline, bool colon) {
    const bool portrait = display_.getDisplayWidth() < display_.getDisplayHeight();
    display_.setFont(u8g2_font_logisoso24_tn);
    if (portrait) {
        if (display_.getStrWidth(first) > 50) display_.setFont(u8g2_font_logisoso16_tn);
        centered(first, baseline);
        display_.setFont(u8g2_font_logisoso24_tn);
        centered(second, baseline + 34);
    } else {
        char text[16];
        snprintf(text, sizeof(text), "%s:%s", first, second);
        if (display_.getStrWidth(text) > 112) display_.setFont(u8g2_font_logisoso16_tn);
        // Fixed positions: hiding ':' never shifts either group of digits.
        const int x = (128 - display_.getStrWidth(text)) / 2;
        const int left = display_.getStrWidth(first);
        display_.drawStr(x, baseline, first);
        if (colon) display_.drawStr(x + left, baseline, ":");
        display_.drawStr(x + left + display_.getStrWidth(":"), baseline, second);
    }
}

void OledUiBackend::progress() {
    // Clockwise remaining arc, beginning at the top centre; 3px round-ended line.
    const float r = 6.0f;
    const float horizontal = display_.getDisplayWidth() - 5.0f - 2 * r;
    const float vertical = display_.getDisplayHeight() - 5.0f - 2 * r;
    const float arc = 1.57079632679f * r;
    const float perimeter = 2 * horizontal + 2 * vertical + 4 * arc;
    if (!model_.device.durationMs || !model_.device.remainingMs) return;
    const float remaining = perimeter * model_.device.remainingMs / model_.device.durationMs;
    for (int pixel = 0; pixel <= int(ceilf(remaining)); ++pixel) {
        float d = fmodf(fminf(float(pixel), remaining) + horizontal / 2, perimeter);
        float x = 0, y = 0;
        const float right = display_.getDisplayWidth() - 3.0f;
        const float bottom = display_.getDisplayHeight() - 3.0f;
        if (d < horizontal) { x = 2 + r + d; y = 2; }
        else if ((d -= horizontal) < arc) { const float a = d / r; x = right-r+r*sinf(a); y = 2+r-r*cosf(a); }
        else if ((d -= arc) < vertical) { x = right; y = 2+r+d; }
        else if ((d -= vertical) < arc) { const float a = d / r; x = right-r+r*cosf(a); y = bottom-r+r*sinf(a); }
        else if ((d -= arc) < horizontal) { x = right-r-d; y = bottom; }
        else if ((d -= horizontal) < arc) { const float a = d / r; x = 2+r-r*sinf(a); y = bottom-r+r*cosf(a); }
        else if ((d -= arc) < vertical) { x = 2; y = bottom-r-d; }
        else { d -= vertical; const float a = d / r; x = 2+r-r*cosf(a); y = 2+r-r*sinf(a); }
        display_.drawDisc(uint8_t(lroundf(x)), uint8_t(lroundf(y)), 1);
    }
}

void OledUiBackend::render(TimeMs now) {
    const u8g2_cb_t* rotations[] = {U8G2_R0, U8G2_R1, U8G2_R2, U8G2_R3};
    display_.setDisplayRotation(rotations[unsigned(model_.device.rotation)]);
    display_.clearBuffer();
    const bool portrait = display_.getDisplayWidth() == board::kOledHeight;
    const bool colon = (now % 1000) < 500;
    if (model_.page == Page::Clock) {
        char hours[8] = "--", minutes[8] = "--", date[16] = "--/--";
        const char* weekday = "---";
        if (model_.clock.valid) {
            const time_t epoch = time_t(model_.clock.epochSeconds);
            struct tm calendar;
            gmtime_r(&epoch, &calendar); // UTC until a product time-zone policy is chosen.
            snprintf(hours, sizeof(hours), "%02d", calendar.tm_hour);
            snprintf(minutes, sizeof(minutes), "%02d", calendar.tm_min);
            snprintf(date, sizeof(date), "%02d/%02d", calendar.tm_mon + 1, calendar.tm_mday);
            const char* days[] = {"SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"};
            weekday = days[calendar.tm_wday];
        }
        display_.setFont(u8g2_font_5x7_tf);
        centered(weekday, portrait ? 16 : 10);
        timeText(hours, minutes, portrait ? 53 : 43, colon);
        display_.setFont(u8g2_font_5x7_tf);
        centered(date, portrait ? 119 : 61);
    } else if (model_.page == Page::Ready || model_.page == Page::Countdown || model_.page == Page::Paused) {
        progress();
        char minutes[8], seconds[8];
        snprintf(minutes, sizeof(minutes), "%02lu", static_cast<unsigned long>(model_.remainingSeconds / 60));
        snprintf(seconds, sizeof(seconds), "%02lu", static_cast<unsigned long>(model_.remainingSeconds % 60));
        const bool paused = model_.page == Page::Paused;
        timeText(minutes, seconds, portrait ? (paused ? 45 : 53) : (paused ? 35 : 43), colon);
        if (paused) {
            const int cx = display_.getDisplayWidth() / 2;
            const int y = portrait ? 100 : 45;
            display_.drawBox(cx - 7, y, 4, 10);
            display_.drawBox(cx + 3, y, 4, 10);
        } else if (model_.page == Page::Ready) {
            display_.setFont(u8g2_font_5x7_tf);
            centered("READY", portrait ? 19 : 13);
        }
    } else if (model_.page == Page::Complete) {
        const int cx = display_.getDisplayWidth() / 2;
        const int y = portrait ? 50 : 23;
        for (int i = -1; i <= 1; ++i) {
            display_.drawLine(cx-16, y+i, cx-5, y+11+i);
            display_.drawLine(cx-5, y+11+i, cx+19, y-15+i);
        }
        display_.setFont(u8g2_font_helvB12_tf);
        centered(portrait ? "FIN" : "FINISH", portrait ? 111 : 58);
    } else {
        display_.setFont(u8g2_font_5x7_tf);
        centered("SETTINGS", portrait ? 61 : 31); // Placeholder, design deferred.
    }
}

void OledUiBackend::tick(TimeMs now) {
    if (!FLIPTICK_LAB) diagnostics_.tick(now);
    if (!available_ || !powered_) return;
    if (!dirty_ && now - lastFrame_ < framePeriod_) return;
    lastFrame_ = now;
    render(now);
    const auto* buffer = display_.getBufferPtr();
    if (dirty_ || memcmp(previous_, buffer, sizeof(previous_)) != 0) {
        const auto before = oledErrors;
        display_.sendBuffer();
        if (oledErrors != before) { dirty_ = false; return; }
        memcpy(previous_, buffer, sizeof(previous_));
        frameRotation_ = unsigned(model_.device.rotation);
        ++frames_;
    }
    if (!visible_) { display_.setPowerSave(0); visible_ = true; }
    dirty_ = false;
}
}
#endif
