#include "UiController.h"
#include "../config/BuildConfig.h"

namespace fliptick {
void UiController::begin() {
    backend_.begin();
    initialized_ = false;
    powered_ = false;
}

Page UiController::pageFor(const Snapshot& s) {
    if (s.state == AppState::Clock && s.soundNoticeActive) return Page::SoundStatus;
    switch (s.state) {
        case AppState::Ready: return Page::Ready;
        case AppState::Countdown: return Page::Countdown;
        case AppState::Paused: return Page::Paused;
        case AppState::Alarm: return s.completionVisible ? Page::Complete : Page::Clock;
        case AppState::Settings: return Page::Settings;
        case AppState::Cancelled: return Page::Cancelled;
        default: return Page::Clock;
    }
}

void UiController::update(TimeMs now, const Snapshot& s, const ClockReading& clock) {
    const Page nextPage = pageFor(s);
    const bool woke = !powered_ && s.displayOn;
    // Hide first on power-off; bind the current page BEFORE exposing it on wake.
    if (!s.displayOn && (!initialized_ || powered_)) backend_.setPower(false);
    const bool transition = !initialized_ || woke || nextPage != page_ || s.revision != revision_ || s.rotation != rotation_;
    if (transition || now - lastModelAt_ >= build::kUiModelPeriodMs) {
        UiModel model;
        model.page = nextPage;
        model.device = s;
        model.clock = clock;
        model.remainingSeconds = s.remainingMs / 1000 + (s.remainingMs % 1000 != 0);
        if (s.durationMs > 0) {
            model.progressPermille = uint16_t((uint64_t(s.durationMs - s.remainingMs) * 1000) / s.durationMs);
        }
        backend_.updateModel(model);
        if (s.displayOn && transition) {
            backend_.showPage(nextPage, nextPage == Page::Cancelled ? Animation::Cancel : Animation::None);
        }
        lastModelAt_ = now;
    }
    if (s.displayOn && (!initialized_ || woke)) backend_.setPower(true);
    powered_ = s.displayOn;
    page_ = nextPage;
    revision_ = s.revision;
    rotation_ = s.rotation;
    initialized_ = true;
    backend_.tick(now);
}
}
