#pragma once
#include "UiBackend.h"
#include <stddef.h>

namespace fliptick {
// Diagnostic backend, not a pixel renderer. Never waits for USB.
class SerialUiBackend final : public UiBackend {
public:
    void begin() override;
    void setPower(bool on) override;
    void showPage(Page page, Animation animation) override;
    void updateModel(const UiModel& model) override { model_ = model; }
    void tick(TimeMs now) override;
private:
    UiModel model_;
    Animation animation_ = Animation::None;
    bool on_ = true;
    bool changed_ = true;
    TimeMs lastReportAt_ = 0;
    char pending_[256] = {};
    size_t length_ = 0;
    size_t offset_ = 0;
};
}
