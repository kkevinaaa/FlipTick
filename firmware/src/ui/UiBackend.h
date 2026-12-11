#pragma once
#include <Lifecycle.h>
#include "../clock/WallClock.h"

namespace fliptick {
enum class Page : uint8_t { Clock, Ready, Countdown, Paused, Complete, Settings, Cancelled, SoundStatus };
enum class Animation : uint8_t {
    None, Start, ChangeFace, Pause, Resume, Cancel, Complete, ReturnClock, OpenSettings, CloseSettings
};

struct UiModel {
    Page page = Page::Clock;
    Snapshot device;
    ClockReading clock;
    TimeMs completionStartedAt = 0;
    uint32_t remainingSeconds = 0;
    uint16_t progressPermille = 0; // Elapsed fraction, 0..1000.
};

// Implement this interface in OledUiBackend when the actual display and
// generated assets are chosen. No generated header leaks into business code.
class UiBackend {
public:
    virtual ~UiBackend() = default;
    virtual void begin() = 0;
    // Off cancels transitions and suspends physical flushing. On exposes the
    // latest bound page, never the old framebuffer. showPage can precede power-on.
    virtual void setPower(bool on) = 0;
    // The single entry for page transitions/generated OLED animations.
    // A new call cancels/replaces the old transition; never block until it ends.
    // Model is already current. None starts no page effect; semantic rotation
    // and digit rolls can follow model changes while already visible.
    // Power-off/wakeup cancels these timelines and exposes the current model.
    virtual void showPage(Page page, Animation animation) = 0;
    // Bind labels, progress and status. This MUST NOT restart page transitions.
    virtual void updateModel(const UiModel& model) = 0;
    // Advance animation/library timers. Must return promptly; no delay().
    virtual void tick(TimeMs now) = 0;
};
}
