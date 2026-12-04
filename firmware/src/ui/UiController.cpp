#include "UiController.h"
#include "../config/BuildConfig.h"

namespace fliptick {
void UiController::begin() {
    backend_.begin();
    initialized_ = false;
    powered_ = false;
}

Page UiController::pageFor(const Snapshot& s) {
    switch (s.state) {
        case AppState::Countdown: return Page::Countdown;
        case AppState::Paused: return Page::Paused;
        case AppState::Alarm: return s.completionVisible ? Page::Complete : Page::Clock;
        case AppState::Settings: return Page::Settings;
        default: return Page::Clock;
    }
}

Animation UiController::animationFor(Change change) {
    switch (change) {
        case Change::Start: return Animation::Start;
        case Change::SwitchFace: return Animation::ChangeFace;
        case Change::Pause: return Animation::Pause;
        case Change::Resume: return Animation::Resume;
        case Change::Cancel: return Animation::Cancel;
        case Change::Complete: return Animation::Complete;
        case Change::PauseExpired: case Change::AlarmFinished: return Animation::ReturnClock;
        case Change::OpenSettings: return Animation::OpenSettings;
        case Change::CloseSettings: return Animation::CloseSettings;
        default: return Animation::None;
    }
}

void UiController::update(TimeMs now, const Snapshot& s, const ClockReading& clock) {
    const Page nextPage = pageFor(s);
    const bool woke = !powered_ && s.displayOn;
    // Hide first on power-off; bind the current page BEFORE exposing it on wake.
    if (!s.displayOn && (!initialized_ || powered_)) backend_.setPower(false);
    const bool transition = !initialized_ || woke || nextPage != page_ || s.revision != revision_;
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
            Animation animation = Animation::None;
            if (initialized_ && s.revision != revision_) {
                // A new business transition may itself wake the screen.
                animation = animationFor(s.change);
            } else if (initialized_ && !woke && nextPage != page_) {
                animation = Animation::ReturnClock;
            }
            backend_.showPage(nextPage, animation);
        }
        lastModelAt_ = now;
    }
    if (s.displayOn && (!initialized_ || woke)) backend_.setPower(true);
    powered_ = s.displayOn;
    page_ = nextPage;
    revision_ = s.revision;
    initialized_ = true;
    backend_.tick(now);
}
}
