#include "OledUiBackend.h"
#include "ColonPixels.h"
#include "Easing.h"
#include "ReboundMotion.h"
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
constexpr unsigned kZeroHoldMs = 150, kZeroFadeMs = 320;
constexpr unsigned kCheckStartMs = kZeroHoldMs + 460;
constexpr unsigned kCheckDrawMs = 540;
constexpr unsigned kCompletionEntryMs = kCheckStartMs + kCheckDrawMs;
constexpr uint8_t bayer[4][4] = {
    {0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}
};

void overlayReadyFlash(uint8_t* buffer, size_t size, uint32_t elapsed) {
    constexpr unsigned holdMs = MotionLayout::kReadyFlashHoldMs, fadeMs = MotionLayout::kReadyFlashFadeMs;
    constexpr unsigned endMs = MotionLayout::kReadyFlashMs;
    if (elapsed >= endMs) return;
    const unsigned level = elapsed <= holdMs ? 8 : (8 * (endMs - elapsed) + fadeMs - 1) / fadeMs;
    // Each buffer byte spans eight physical rows, or two identical Bayer tiles.
    uint8_t columns[4] = {};
    for (unsigned x = 0; x < 4; ++x) {
        for (unsigned y = 0; y < 4; ++y) {
            if (bayer[y][x] < level) columns[x] |= 0x11 << y;
        }
    }
    for (size_t i = 0; i < size; ++i) buffer[i] |= columns[i % 4];
}

float phase(TimeMs elapsed, unsigned start, unsigned duration) {
    if (elapsed <= start) return 0;
    return elapsed >= start + duration ? 1.0f : float(elapsed - start) / duration;
}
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
    motionLayout_.reset();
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
    if (model.page == Page::Cancelled && model_.page != Page::Cancelled) {
        const bool fromTimer = visible_ && frameValid_ &&
            (model_.page == Page::Countdown || model_.page == Page::Paused);
        cancelledPauseIcon_ = fromTimer ? motionLayout_.pauseIconPosition() : float(model.device.cancelledFromPause);
        cancelledPauseText_ = fromTimer ? motionLayout_.pauseTextPosition() : float(model.device.cancelledFromPause);
    }
    if(model.device.rotation!=model_.device.rotation || model.page!=model_.page)nextFrameAt_=0;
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
    const uint8_t* font=model_.page!=Page::Clock&&model_.device.durationMs>=6000000u?
        u8g2_font_logisoso16_tn:u8g2_font_logisoso24_tn;
    display_.setFont(font);
    if (portrait) {
        centered(first, baseline);
        centered(second, baseline + 34);
    } else {
        char text[16];
        snprintf(text, sizeof(text), "%s:%s", first, second);
        if (display_.getStrWidth(text) > 112) display_.setFont(u8g2_font_logisoso16_tn);
        // Fixed positions: hiding ':' never shifts either group of digits.
        const int x = (128 - display_.getStrWidth(text)) / 2;
        const int left = display_.getStrWidth(first);
        display_.drawStr(x, baseline, first);
        if (colon) {
            const bool compact=font==u8g2_font_logisoso16_tn;
            const int cx=x+left+(display_.getStrWidth(":")-2)/2;
            for(int dot=0;dot<2;++dot)for(int i=0;i<4;++i)
                display_.drawPixel(cx+colonPixels::dx[i],baseline-
                    (dot?colonPixels::lowerOffset(compact):colonPixels::upperOffset(compact))+colonPixels::dy[i]);
        }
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
        if(betweenPages_&&pixel%32==0)betweenPages_(pageContext_);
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
    auto noise = [](uint32_t n) -> uint32_t {
        n ^= n >> 16; n *= 0x7feb352dU; n ^= n >> 15;
        n *= 0x846ca68bU; return n ^ (n >> 16);
    };
    // Only the central numeric/text window may contain glitch pixels.
    const int left=portrait?5:8,right=w-left,top=portrait?29:17,bottom=portrait?99:47;
    auto pixel = [&](int x,int y) {
        if(x>=left&&x<right&&y>=top&&y<bottom)display_.drawPixel(x,y);
    };
    // Reconstruct the frozen numeric value, then dissolve/displace its rows.
    // The boundary and pause icon never enter this scratch image.
    uint8_t source[1024]={};
    if(elapsed<800) {
        char minutes[8],seconds[8];
        const uint32_t value=(model_.device.cancelledRemainingMs+999)/1000;
        snprintf(minutes,sizeof(minutes),"%02lu",(unsigned long)(value/60));
        snprintf(seconds,sizeof(seconds),"%02lu",(unsigned long)(value%60));
        timeText(minutes,seconds,lroundf((portrait?59:43)-(portrait?14:8)*cancelledPauseText_),true);
        memcpy(source,display_.getBufferPtr(),sizeof(source));display_.clearBuffer();
    }
    if(elapsed<1000) {
        const float t=float(elapsed)/1000;
        const float eased=easing::easeInOutQuart(t);
        progress(uint32_t(model_.device.cancelledRemainingMs*(1-eased)),model_.device.durationMs);
    }
    if(cancelledPauseIcon_>0&&elapsed<400) {
        const float visible=cancelledPauseIcon_*(1-easing::easeOutCubic(easing::progress(elapsed,400)));
        const int y=lroundf(h-(portrait?28:19)*visible);
        for(int dy=0;dy<10;++dy)for(int dx=0;dx<4;++dx) {
            if(y+dy<h) {display_.drawPixel(w/2-7+dx,y+dy);display_.drawPixel(w/2+3+dx,y+dy);}
        }
    }
    const int frame=int(elapsed/65);
    if(elapsed<800) {
        for(int y=top;y<bottom;++y) {
            if(betweenPages_&&y%8==0)betweenPages_(pageContext_);
            const int shift=elapsed<80?0:int(noise(frame*101+y/3)%13)-6;
            for(int x=left;x<right;++x) {
                int px=x,py=y;
                switch(unsigned(model_.device.rotation)) {
                case 1:px=127-y;py=x;break;
                case 2:px=127-x;py=63-y;break;
                case 3:px=y;py=63-x;break;
                }
                if((source[(py/8)*128+px]&(1<<(py%8)))&&noise(y*w+x)%800>=elapsed)
                    pixel(x+shift,y);
            }
        }
    }
    static const uint8_t glyphs[6][7] = {
        {14,17,16,16,16,17,14},{14,17,17,31,17,17,17},
        {17,25,25,21,19,19,17},{14,17,16,16,16,17,14},
        {31,16,16,30,16,16,31},{16,16,16,16,16,16,31}
    };
    // 3x source glyphs: 21px high. Portrait uses CAN / CEL in the same
    // central region as the two numeric rows, rather than scattering full-height.
    const int strength=elapsed<1600?int((1600-elapsed)*6/1600):0;
    for(int letter=0;letter<6;++letter) {
        const int baseX=portrait?(w-51)/2+(letter%3)*18:(w-105)/2+letter*18;
        const int baseY=portrait?41+(letter/3)*25:22;
        for(int row=0;row<21;++row) {
            const uint32_t seed=noise(letter*137+row/3*47+frame*101);
            const int shift=strength&&seed%4==0?int(seed%uint32_t(2*strength+1))-strength:0;
            if(elapsed<uint32_t(220+letter*45+noise(letter*23+row/3)%420))continue;
            for(int col=0;col<15;++col)if(glyphs[letter][row/3]&(1<<(4-col/3)))
                pixel(baseX+col+shift,baseY+row);
        }
    }
    if(elapsed>=80&&elapsed<1400) {
        for(int i=0;i<strength*2;++i) {
            const uint32_t n=noise(frame*193+i*79+7);
            const int x=left+int(n%unsigned(right-left)),y=top+int((n>>8)%unsigned(bottom-top));
            for(int k=0;k<2+strength;++k)if(k%4!=3)pixel(x+k,y);
        }
    }
}

void OledUiBackend::renderCompletion(TimeMs elapsed, bool portrait) {
    const int width = display_.getDisplayWidth();
    if (elapsed < kZeroHoldMs + kZeroFadeMs) {
        const int baseline = portrait ? 59 : 43;
        timeText("00", "00", baseline, true);
        if (elapsed > kZeroHoldMs) {
            // Stable spatial thresholds: each lit pixel disappears only once.
            // Rows overlap in time, with the lower rows of each glyph fading first.
            const int ascent = display_.getAscent();
            const int height = ascent - display_.getDescent() + 1;
            const float fade = phase(elapsed, kZeroHoldMs, kZeroFadeMs);
            display_.setDrawColor(0);
            for (int row = 0; row < (portrait ? 2 : 1); ++row) {
                for (int dy = 0; dy < height; ++dy) {
                    const int y = baseline + row * 34 - ascent + dy;
                    const float cutoff = fade * 22 - 6.0f * (height - 1 - dy) / (height - 1);
                    for (int x = 0; x < width; ++x) {
                        if (bayer[dy & 3][x & 3] + 0.5f < cutoff) display_.drawPixel(x, y);
                    }
                    if (betweenPages_ && dy % 8 == 0) betweenPages_(pageContext_);
                }
            }
            display_.setDrawColor(1);
        }
    }

    display_.setFont(u8g2_font_helvB12_tf);
    const int landing = portrait ? 111 : 58;
    const int start = display_.getDisplayHeight() + display_.getAscent();
    const TimeMs slideAge = elapsed > kZeroHoldMs ? elapsed - kZeroHoldMs : 0;
    const int baseline = lroundf(rebound::sample({float(start)}, landing, -rebound::firstPixels(portrait),
                                -rebound::secondPixels(portrait), rebound::kEntryRiseMs, portrait, slideAge).position);
    centered(portrait ? "FIN" : "FINISH", baseline);

    if (elapsed <= kCheckStartMs) return;
    const int cx = width / 2, y = portrait ? 50 : 23;
    const float first = hypotf(11, 11), second = hypotf(24, 26);
    const float distance = (first + second) * easing::easeInOutQuint(phase(elapsed, kCheckStartMs, kCheckDrawMs));
    const float down = fminf(1, distance / first);
    thickLine(cx - 16, y, cx - 16 + lroundf(11 * down), y + lroundf(11 * down));
    if (distance > first) {
        const float up = (distance - first) / second;
        thickLine(cx - 5, y + 11, cx - 5 + lroundf(24 * up), y + 11 - lroundf(26 * up));
    }
}

void OledUiBackend::render(TimeMs now) {
    if(motionLayout_.render(display_,model_,now,powered_&&visible_&&frameValid_))return;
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
        } else if (motionLayout_.readyLabelHeight() > 0) {
            display_.setFont(u8g2_font_5x7_tf);
            // Only add lit glyph pixels as the label passes over the progress ring.
            display_.setFontMode(1);
            centered("READY", lroundf((portrait ? 19 : 13) * motionLayout_.readyLabelHeight()));
            display_.setFontMode(0);
        }
    } else if (model_.page == Page::SoundStatus) {
        display_.setFont(u8g2_font_wqy12_t_gb2312);
        const char* text = model_.device.alarmEnabled ? "响铃" : "静音";
        const int baseline = (display_.getDisplayHeight() + display_.getAscent() + display_.getDescent()) / 2;
        display_.drawUTF8((int(display_.getDisplayWidth()) - display_.getUTF8Width(text)) / 2, baseline, text);
    } else if (model_.page == Page::Cancelled) {
        renderCancellation(now);
    } else if (model_.page == Page::Complete) {
        renderCompletion(now - model_.completionStartedAt, portrait);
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
    const int64_t renderStarted=esp_timer_get_time();
    render(now);
    overlayReadyFlash(display_.getBufferPtr(), sizeof(previous_), motionLayout_.readyExitElapsed(now));
    renderUs_=esp_timer_get_time()-renderStarted;
    const bool enteringCompletion = model_.page == Page::Complete && now - model_.completionStartedAt < kCompletionEntryMs;
    const bool leavingReady = motionLayout_.leavingReady(now);
    const uint32_t period = (turning() || rolling() || motionLayout_.pauseMoving() || motionLayout_.clockReadyMoving() || enteringCompletion || leavingReady) ? 33 : framePeriod_;
    const auto* buffer = display_.getBufferPtr();
    if (dirty_ || !frameValid_ || memcmp(previous_, buffer, sizeof(previous_)) != 0) {
        const auto before = oledErrors;
        const TimeMs started = esp_timer_get_time() / 1000;
        payloadBytes_ = 0;
        if(partialUpdates_ && frameValid_ && visible_) {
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
                if(betweenPages_)betweenPages_(pageContext_);
                if(oledErrors!=before)break;
            }
        } else {
            for(uint8_t row=0;row<8;++row) {
                display_.updateDisplayArea(0,row,16,1);payloadBytes_+=128;
                if(betweenPages_)betweenPages_(pageContext_);
                if(oledErrors!=before)break;
            }
        }
        if (oledErrors == before && (!visible_ || !frameValid_)) display_.setPowerSave(0);
        const TimeMs finished = esp_timer_get_time() / 1000;
        writeMs_ = uint32_t(finished - started);
        writeTotalMs_ += writeMs_;payloadTotalBytes_ += payloadBytes_;
        // Page callbacks sample between completed transactions. Backends with
        // no sampler still leave a sampling window after large shared writes.
        nextFrameAt_ = max(now + period, finished + (FLIPTICK_LAB&&!betweenPages_ ? 20 : 0));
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
#if FLIPTICK_BUS_BENCH
        if(tracing_&&traceCount_<32) {
            auto& f=trace_[traceCount_++];f.ms=now;f.fraction=lroundf(motionLayout_.turnFraction()*1000);
            f.arcLength=motionLayout_.arcLength();
            f.page=unsigned(model_.page);f.rotation=frameRotation_;
            f.turning=turning();f.rolling=rolling();memcpy(f.pixels,previous_,1024);
            if(traceCount_==32)tracing_=false;
        }
#endif
    } else nextFrameAt_ = now + period;
    dirty_ = false;
}
}
#endif
