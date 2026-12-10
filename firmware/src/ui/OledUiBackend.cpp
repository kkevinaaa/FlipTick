#include "OledUiBackend.h"
#if FLIPTICK_OLED
#include "../config/BoardConfig.h"
#include <Wire.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <esp_timer.h>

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
    // Wire owns these pins. With our byte callback, keep U8g2 GPIO pins unset:
    // its generic GPIO init would otherwise replace the hardware I2C pin modes.
    display_.getU8x8()->byte_cb = checkedBytes;
    display_.begin();
    display_.setContrast(board::kOledContrast);
    display_.setPowerSave(1);
    Serial.println("OLED UI ready: h/v/j/k rotation, t demo clock, n unset clock; 1-4 faces, u pause, z then s cancel.");
}

void OledUiBackend::setPower(bool on) {
    diagnostics_.setPower(on);
    powered_ = on;
    nextFrameAt_ = 0; // Power changes must not wait for the regular frame cadence.
    dirty_ = true;
    // tick() applies power commands too, so failures can be retried at a
    // bounded rate without claiming the physical screen changed successfully.
}
void OledUiBackend::showPage(Page page, Animation animation) {
    diagnostics_.showPage(page, animation);
    dirty_ = true; // Cancellation uses its absolute business timestamp, never restarts here.
}
void OledUiBackend::updateModel(const UiModel& model) {
    model_ = model;
    diagnostics_.updateModel(model);
}
void OledUiBackend::centered(const char* text, int baseline) {
    display_.drawStr((int(display_.getDisplayWidth()) - display_.getStrWidth(text)) / 2, baseline, text);
}
void OledUiBackend::spacedText(const char* text, int baseline, int spacing) {
    int width = 0;
    for (const char* p = text; *p; ++p) {
        const char glyph[2] = {*p, 0};
        width += display_.getStrWidth(glyph) + (p[1] ? spacing : 0);
    }
    int x = (int(display_.getDisplayWidth()) - width) / 2;
    for (const char* p = text; *p; ++p) {
        display_.drawGlyph(x, baseline, *p);
        const char glyph[2] = {*p, 0};
        x += display_.getStrWidth(glyph) + spacing;
    }
}
void OledUiBackend::thickLine(int x0, int y0, int x1, int y1) {
    const int steps = max(abs(x1-x0), abs(y1-y0));
    for (int i = 0; i <= steps; ++i) {
        const float t = steps ? float(i)/steps : 0;
        display_.drawDisc(lroundf(x0+(x1-x0)*t), lroundf(y0+(y1-y0)*t), 2);
    }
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

void OledUiBackend::progress(uint32_t remainingMs, uint32_t durationMs) {
    // Clockwise remaining arc, beginning at the top centre; 5px round-ended line.
    const float r = 6.0f;
    const float horizontal = display_.getDisplayWidth() - 5.0f - 2 * r;
    const float vertical = display_.getDisplayHeight() - 5.0f - 2 * r;
    const float arc = 1.57079632679f * r;
    const float perimeter = 2 * horizontal + 2 * vertical + 4 * arc;
    if (!durationMs || !remainingMs) return;
    const float remaining = perimeter * remainingMs / durationMs;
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
        display_.drawDisc(uint8_t(lroundf(x)), uint8_t(lroundf(y)), 2);
    }
}


void OledUiBackend::renderCancellation(TimeMs now) {
    const TimeMs elapsed = now - model_.device.cancelStartedMs;
    const int w = display_.getDisplayWidth(), h = display_.getDisplayHeight();
    const bool portrait = w < h;
    // Reproducible pixel breakup, independent of refresh/mirror rates.
    auto noise = [](uint32_t n) -> uint32_t {
        n ^= n >> 16; n *= 0x7feb352dU; n ^= n >> 15;
        n *= 0x846ca68bU; return n ^ (n >> 16);
    };
    auto pixel = [&](int x, int y) {
        if (x >= 0 && y >= 0 && x < w && y < h) display_.drawPixel(x, y);
    };
    if (elapsed < 1000) {
        progress(model_.device.cancelledRemainingMs, model_.device.durationMs);
        // Stable random thresholds dissolve the existing arc, not a new full ring.
        display_.setDrawColor(0);
        for (int y = 0; y < h; ++y)
            for (int x = 0; x < w; ++x)
                if (noise(uint32_t(y*w+x)+19) % 1000 < elapsed) pixel(x,y);
        display_.setDrawColor(1);
    }
    // Paused source's bars slide below the screen in 400ms.
    if (model_.device.cancelledFromPause && elapsed < 400) {
        const int y0 = portrait ? 100 : 45;
        const int y = y0 + int(elapsed) * (h-y0+10) / 400;
        for (int dy=0;dy<10;++dy) for (int dx=0;dx<4;++dx) {
            pixel(w/2-7+dx,y+dy);pixel(w/2+3+dx,y+dy);
        }
    }
    // 5x7 source glyphs, doubled with a 3px italic shear. White-only OLED;
    // avoid temporal greyscale and whole-screen inversion flashes.
    static const uint8_t glyphs[6][7] = {
        {14,17,16,16,16,17,14}, // C
        {14,17,17,31,17,17,17}, // A
        {17,25,25,21,19,19,17}, // N
        {14,17,16,16,16,17,14}, // C
        {31,16,16,30,16,16,31}, // E
        {16,16,16,16,16,16,31}  // L
    };
    const int frame = int(elapsed / 80); // ~12.5 visual changes/sec, no delays.
    const int strength = elapsed < 2000 ? int((2000-elapsed)*8/2000) : 0;
    for (int letter=0;letter<6;++letter) {
        const int baseX = portrait ? 10+letter*6 : 15+letter*17;
        const int baseY = portrait ? 12+letter*18 : 25;
        for (int row=0;row<14;++row) {
            const uint32_t seed = noise(letter*137+(row/3)*47+frame*101);
            const int shift = strength && seed%4==0 ? int(seed%uint32_t(2*strength+1))-strength : 0;
            // Reveal staggered rows over the first ~1.2s; settle all slices at 2s.
            if (elapsed < uint32_t(120+letter*90+noise(letter*23+row/2)%500)) continue;
            for (int col=0;col<10;++col) if (glyphs[letter][row/2] & (1 << (4-col/2))) {
                const int x=baseX+col+(13-row)/4+shift,y=baseY+row;
                pixel(x,y);
                // Sparse trailing echoes, localized to the word.
                if (strength && seed%5==0 && col%2==0) pixel(x-strength-2,y);
            }
        }
    }
    if (elapsed < 2000) {
        // Thin broken streaks around the letters. They decay, never obscure
        // the final CANCEL and never extend beyond the logical canvas.
        const int count = 3+strength*2;
        for (int i=0;i<count;++i) {
            const uint32_t n=noise(frame*193+i*79+7);
            const int x=portrait ? 7+int(n%48) : 8+int(n%108);
            const int y=portrait ? 9+int((n>>8)%109) : 17+int((n>>8)%30);
            const int length=2+int((n>>16)%uint32_t(2+strength));
            for(int k=0;k<length;++k) if(k%4!=3) pixel(x+k,y);
        }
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
            // Keep synchronization timestamps in UTC; convert only for display.
            const time_t epoch = time_t(model_.clock.epochSeconds + 8 * 3600);
            struct tm calendar;
            gmtime_r(&epoch, &calendar); // Beijing time, including date/weekday rollover.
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
        progress(model_.device.remainingMs, model_.device.durationMs);
        char minutes[8], seconds[8];
        snprintf(minutes, sizeof(minutes), "%02lu", static_cast<unsigned long>(model_.remainingSeconds / 60));
        snprintf(seconds, sizeof(seconds), "%02lu", static_cast<unsigned long>(model_.remainingSeconds % 60));
        const bool paused = model_.page == Page::Paused;
        // Two 24px digit rows span y=baseline-24 through baseline+33.
        // Baseline 59 centres their visible pixels at y=63.5 on 64x128.
        const int portraitBaseline=paused?45:59;
        timeText(minutes, seconds, portrait ? portraitBaseline : (paused ? 35 : 43), colon);
        if (paused) {
            const int cx = display_.getDisplayWidth() / 2;
            const int y = portrait ? 100 : 45;
            display_.drawBox(cx - 7, y, 4, 10);
            display_.drawBox(cx + 3, y, 4, 10);
        } else if (model_.page == Page::Ready) {
            display_.setFont(u8g2_font_5x7_tf);
            centered("READY", portrait ? 19 : 13);
        }
    } else if (model_.page == Page::SoundStatus) {
        display_.setFont(u8g2_font_wqy12_t_gb2312);
        const char* text = model_.device.alarmEnabled ? "响铃" : "静音";
        const int baseline = (display_.getDisplayHeight() + display_.getAscent() + display_.getDescent()) / 2;
        display_.drawUTF8((int(display_.getDisplayWidth()) - display_.getUTF8Width(text)) / 2, baseline, text);
    } else if (model_.page == Page::Cancelled) {
        renderCancellation(now);
    } else if (model_.page == Page::Complete) {
        const int cx = display_.getDisplayWidth() / 2;
        const int y = portrait ? 50 : 23;
        thickLine(cx-16, y, cx-5, y+11);
        thickLine(cx-5, y+11, cx+19, y-15);
        display_.setFont(u8g2_font_helvB12_tf);
        centered(portrait ? "FIN" : "FINISH", portrait ? 111 : 58);
    } else {
        display_.setFont(u8g2_font_5x7_tf);
        centered("SETTINGS", portrait ? 61 : 31); // Placeholder, design deferred.
    }
}

void OledUiBackend::tick(TimeMs now) {
    if (!FLIPTICK_LAB) diagnostics_.tick(now);
    if (!available_) return;
    if (now < nextFrameAt_) return;
    if (!powered_) {
        if (!visible_ && frameValid_) return;
        const auto before = oledErrors;
        display_.setPowerSave(1);
        nextFrameAt_ = TimeMs(esp_timer_get_time() / 1000) + 200;
        frameValid_ = oledErrors == before;
        if (frameValid_) visible_ = false;
        return;
    }
    render(now);
    const auto* buffer = display_.getBufferPtr();
    if (dirty_ || !frameValid_ || memcmp(previous_, buffer, sizeof(previous_)) != 0) {
        const auto before = oledErrors;
        const TimeMs started = esp_timer_get_time() / 1000;
        payloadBytes_ = 0;
        if(partialUpdates_ && frameValid_ && visible_ && frameRotation_==unsigned(model_.device.rotation)) {
            // Compare physical buffer tiles, so this also works for R1/R2/R3.
            // Each row is 16 tiles of 8 bytes, irrespective of logical rotation.
            for(uint8_t row=0;row<8;++row) {
                uint8_t first=16,last=0;
                for(uint8_t col=0;col<16;++col) {
                    const unsigned offset=row*128+col*8;
                    if(memcmp(previous_+offset,buffer+offset,8)!=0) { first=min(first,col);last=col; }
                }
                if(first<16) {
                    display_.updateDisplayArea(first,row,last-first+1,1);
                    payloadBytes_+=(last-first+1)*8;
                }
            }
        } else { display_.sendBuffer();payloadBytes_=1024; }
        if (oledErrors == before && (!visible_ || !frameValid_)) display_.setPowerSave(0);
        const TimeMs finished = esp_timer_get_time() / 1000;
        writeMs_ = uint32_t(finished - started);
        writeTotalMs_ += writeMs_;payloadTotalBytes_ += payloadBytes_;
        // Even at 400kHz a full transition takes ~30ms. Leave sampling time
        // after large writes; steady animations normally use small dirty areas.
        nextFrameAt_ = max(now + framePeriod_, finished + (FLIPTICK_LAB ? 20 : 0));
        if (oledErrors != before) {
            // A partial transfer leaves unknown pixels on the physical OLED.
            // Preserve the last successful mirror and force a full retry,
            // even if the next model happens to equal the old buffer.
            frameValid_ = false;dirty_ = true;
            nextFrameAt_ = max(nextFrameAt_, finished + 200);
            return;
        }
        memcpy(previous_, buffer, sizeof(previous_));
        frameRotation_ = unsigned(model_.device.rotation);
        frameValid_ = true;visible_ = true;
        ++frames_;
    } else nextFrameAt_ = now + framePeriod_;
    dirty_ = false;
}
}
#endif
