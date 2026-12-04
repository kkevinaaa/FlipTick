#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_OLED
#include <U8g2lib.h>
#include "SerialUiBackend.h"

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
    const uint8_t* pixels() const { return previous_; }
    uint32_t frames() const { return frames_; }
    uint32_t errors() const;
    uint8_t frameRotation() const { return frameRotation_; }
private:
    uint32_t framePeriod_ = FLIPTICK_LAB ? 200 : 50;
    uint32_t frames_ = 0;
    uint8_t frameRotation_ = 0;
    void render(TimeMs now);
    void timeText(const char* first, const char* second, int baseline, bool colon);
    void centered(const char* text, int baseline);
    void progress();
    U8G2_SSD1306_128X64_NONAME_F_HW_I2C display_{U8G2_R0, U8X8_PIN_NONE};
    SerialUiBackend diagnostics_;
    UiModel model_;
    TimeMs lastFrame_ = 0;
    bool available_ = false;
    bool powered_ = false;
    bool visible_ = false;
    bool dirty_ = true;
    uint8_t previous_[1024] = {};
};
}
#endif
