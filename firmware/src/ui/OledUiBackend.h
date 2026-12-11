#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_OLED
#include <U8g2lib.h>
#include "SerialUiBackend.h"
#include "MotionLayout.h"

namespace fliptick {
// Initial hardware adapter; keep local until repeatable integrated validation.
class OledUiBackend final : public UiBackend {
public:
    void begin() override;
    void setPower(bool on) override;
    void showPage(Page page, Animation animation) override;
    void updateModel(const UiModel& model) override;
    void tick(TimeMs now) override;
    void setRefreshHz(uint8_t hz) { framePeriod_ = 1000 / hz; }
    bool available() const { return available_; }
    bool visible() const { return visible_; }
    bool frameValid() const { return frameValid_; }
    const uint8_t* pixels() const { return previous_; }
    uint32_t frames() const { return frames_; }
    uint32_t writeMs() const { return writeMs_; }
    uint32_t errors() const;
    uint32_t payloadBytes() const { return payloadBytes_; }
    void setBetweenPages(void (*callback)(void*),void* context) {
        betweenPages_=callback;pageContext_=context;motionLayout_.setCooperate(callback,context);
    }
    bool turning() const { return motionLayout_.turning(); }
    bool rolling() const { return motionLayout_.rolling(); }
    uint32_t turns() const { return motionLayout_.turns(); }
    uint32_t renderUs() const { return renderUs_; }
#if FLIPTICK_BUS_BENCH
    void setPartialUpdates(bool enabled) { partialUpdates_ = enabled; }
    uint32_t writeTotalMs() const { return writeTotalMs_; }
    uint32_t payloadTotalBytes() const { return payloadTotalBytes_; }
    struct TraceFrame { TimeMs ms; uint16_t fraction; bool turning,rolling; float arcLength; uint8_t page,rotation; uint8_t pixels[1024]; };
    void startTrace() { traceCount_=0;tracing_=true; }
    void stopTrace() { tracing_=false; }
    uint8_t traceCount() const { return traceCount_; }
    const TraceFrame& traceFrame(uint8_t i) const { return trace_[i]; }
#endif
    uint8_t frameRotation() const { return frameRotation_; }
private:
    uint32_t framePeriod_ = FLIPTICK_LAB ? 1000 / 15 : 50;
    uint32_t frames_ = 0;
    uint8_t frameRotation_ = 0;
    void render(TimeMs now);
    void timeText(const char* first, const char* second, int baseline, bool colon);
    void centered(const char* text, int baseline);
    void spacedText(const char* text, int baseline, int spacing);
    void thickLine(int x0, int y0, int x1, int y1);
    void progress(uint32_t remainingMs, uint32_t durationMs);
    void renderCancellation(TimeMs now);
    void renderCompletion(TimeMs elapsed, bool portrait);
    U8G2_SSD1306_128X64_NONAME_F_HW_I2C display_{U8G2_R0, U8X8_PIN_NONE};
    SerialUiBackend diagnostics_;
    UiModel model_;
    float cancelledPauseIcon_ = 0, cancelledPauseText_ = 0;
    TimeMs nextFrameAt_ = 0;
    uint32_t writeMs_ = 0;
    uint32_t renderUs_=0;
    bool partialUpdates_ = true;
    uint32_t payloadBytes_ = 0;
    uint32_t writeTotalMs_ = 0, payloadTotalBytes_ = 0;
    bool available_ = false;
    bool powered_ = false;
    bool visible_ = false;
    bool frameValid_ = false;
    bool dirty_ = true;
    uint8_t previous_[1024] = {};
    MotionLayout motionLayout_;
    void (*betweenPages_)(void*)=nullptr;
    void* pageContext_=nullptr;
#if FLIPTICK_BUS_BENCH
    TraceFrame trace_[32];
    uint8_t traceCount_=0; bool tracing_=false;
#endif
};
}
#endif
