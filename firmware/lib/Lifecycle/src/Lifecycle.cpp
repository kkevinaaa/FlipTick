#include "Lifecycle.h"

namespace fliptick {
namespace {
uint32_t boundedElapsed(TimeMs now, TimeMs since) {
    const TimeMs elapsed = now - since;
    return elapsed > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(elapsed);
}
}

Lifecycle::Lifecycle(RuntimeConfig config) : config_(config) {}

void Lifecycle::begin(TimeMs now) {
    state_ = AppState::Clock;
    rotation_ = DisplayRotation::Landscape;
    readyStarted_ = now;
    stableFace_ = handledFace_ = activeFace_ = FaceId::Unknown;
    displayOn_ = true;
    shakeArmed_ = hasAcceptedShake_ = false;
    durationMs_ = frozenRemainingMs_ = 0;
    countdownDeadline_ = pauseStarted_ = alarmStarted_ = now;
    lastActivity_ = lastSettingsActivity_ = lastShake_ = now;
    revision_ = 0;
    announce(Change::Boot);
}

bool Lifecycle::isTimerFace(FaceId face) {
    return face >= FaceId::Face1 && face <= FaceId::Face4;
}

void Lifecycle::announce(Change change) {
    change_ = change;
    ++revision_;
}

void Lifecycle::touch(TimeMs now) {
    if (!displayOn_) shakeArmed_ = false;
    displayOn_ = true;
    lastActivity_ = now;
}

uint32_t Lifecycle::remaining(TimeMs now) const {
    if (state_ == AppState::Paused || state_ == AppState::Ready) return frozenRemainingMs_;
    if (state_ != AppState::Countdown || now >= countdownDeadline_) return 0;
    return static_cast<uint32_t>(countdownDeadline_ - now);
}

void Lifecycle::selectDuration(FaceId face, TimeMs now) {
    state_ = AppState::Ready;
    activeFace_ = face;
    durationMs_ = frozenRemainingMs_ = config_.faceDurationMs[static_cast<uint8_t>(face) - 1];
    readyStarted_ = now;
    announce(Change::SelectDuration);
    touch(now);
}

void Lifecycle::start(FaceId face, TimeMs now, Change change) {
    const uint32_t duration = config_.faceDurationMs[static_cast<uint8_t>(face) - 1];
    if (duration == 0) return;
    activeFace_ = face;
    durationMs_ = frozenRemainingMs_ = duration;
    countdownDeadline_ = now + duration;
    state_ = AppState::Countdown;
    announce(change);
    touch(now);
}

void Lifecycle::returnToClock(TimeMs now, Change change) {
    state_ = AppState::Clock;
    activeFace_ = FaceId::Unknown;
    durationMs_ = frozenRemainingMs_ = 0;
    // Holding the same face after completion/cancellation must not restart it.
    handledFace_ = stableFace_;
    announce(change);
    touch(now);
}

bool Lifecycle::advanceDeadlines(TimeMs now) {
    bool changed = false;
    if (state_ == AppState::Countdown && now >= countdownDeadline_) {
        state_ = AppState::Alarm;
        // Preserve the deadline even if the loop was delayed or asleep.
        alarmStarted_ = countdownDeadline_;
        frozenRemainingMs_ = 0;
        handledFace_ = stableFace_;
        announce(Change::Complete);
        touch(now);
        changed = true;
    }
    if (state_ == AppState::Paused && now - pauseStarted_ >= config_.maxPauseMs) {
        returnToClock(now, Change::PauseExpired);
        changed = true;
    }
    if (state_ == AppState::Alarm) {
        const TimeMs elapsed = now - alarmStarted_;
        const bool soundDone = !config_.alarmEnabled || elapsed >= config_.alarmMs;
        if (soundDone && elapsed >= config_.completionMs) {
            returnToClock(now, Change::AlarmFinished);
            changed = true;
        }
    }
    return changed;
}

void Lifecycle::acceptFace(FaceId face, TimeMs now) {
    if (face == FaceId::Unknown || face == handledFace_) return;
    handledFace_ = face;
    if (state_ == AppState::Clock && isTimerFace(face)) {
        selectDuration(face, now);
    } else if (state_ == AppState::Ready) {
        if (isTimerFace(face)) selectDuration(face, now);
        else returnToClock(now, Change::Cancel);
    } else if (state_ == AppState::Countdown) {
        if (face == FaceId::ScreenUp) {
            frozenRemainingMs_ = remaining(now);
            pauseStarted_ = now;
            state_ = AppState::Paused;
            announce(Change::Pause);
            touch(now);
        } else if (isTimerFace(face)) {
            // Once started, face labels never replace this session's duration.
            touch(now);
        }
    } else if (state_ == AppState::Paused && isTimerFace(face)) {
        countdownDeadline_ = now + frozenRemainingMs_;
        state_ = AppState::Countdown;
        announce(Change::Resume);
        touch(now);
    }
    // Interim policy: ScreenDown cancels Ready, but preserves active sessions.
}

void Lifecycle::step(TimeMs now, const InputFrame& input) {
    const bool offAtEntry = !displayOn_;
    if (input.rotation <= DisplayRotation::PortraitReverse && input.rotation != rotation_) {
        rotation_ = input.rotation;
        touch(now);
    }
    // Due business deadlines win over gestures in the same frame.
    bool deadlineChanged = advanceDeadlines(now);
    if (state_ == AppState::Settings) {
        // Connection keeps the session alive, but does not keep OLED on.
        if (input.settingsConnected) lastSettingsActivity_ = now;
        if (now - lastSettingsActivity_ >= config_.settingsTimeoutMs) {
            returnToClock(now, Change::CloseSettings);
            deadlineChanged = true;
        }
    }
    if (displayOn_ && now - lastActivity_ >= config_.screenOffMs) {
        displayOn_ = false;
        shakeArmed_ = false;
    }
    const bool wasOff = offAtEntry || !displayOn_;
    if (input.stableFace != FaceId::Unknown && input.stableFace <= FaceId::ScreenDown) {
        stableFace_ = input.stableFace;
    }
    if (input.activity || input.shake) touch(now);
    const bool canShake = !wasOff && shakeArmed_ &&
        (!hasAcceptedShake_ || now - lastShake_ >= config_.shakeCooldownMs);
    bool consumedShake = false;
    if (!deadlineChanged && input.shake && canShake) {
        if (state_ == AppState::Ready || state_ == AppState::Countdown || state_ == AppState::Paused) {
            returnToClock(now, Change::Cancel);
            consumedShake = true;
        } else if (state_ == AppState::Clock) {
            state_ = AppState::Settings;
            lastSettingsActivity_ = now;
            handledFace_ = stableFace_;
            announce(Change::OpenSettings);
            touch(now);
            consumedShake = true;
        }
        if (consumedShake) {
            lastShake_ = now;
            hasAcceptedShake_ = true;
        }
    }
    if (input.shake) shakeArmed_ = false;
    if (state_ == AppState::Settings) {
        if (input.settingsActivity) {
            lastSettingsActivity_ = now;
            touch(now);
        }
        if (input.closeSettings) returnToClock(now, Change::CloseSettings);
        handledFace_ = stableFace_;
    } else if (state_ == AppState::Alarm || deadlineChanged || consumedShake) {
        handledFace_ = stableFace_;
    } else {
        acceptFace(stableFace_, now);
    }
    if (state_ == AppState::Ready && (input.poseUnstable || input.activity)) readyStarted_ = now;
    // Process a new face/cancel before confirming, including at the 5s boundary.
    if (state_ == AppState::Ready && now - readyStarted_ >= config_.startConfirmMs) {
        const TimeMs confirmedAt = readyStarted_ + config_.startConfirmMs;
        start(activeFace_, confirmedAt, Change::Start);
        touch(now);
        advanceDeadlines(now);
    }
    if (input.settled && !input.activity && !input.shake && displayOn_) shakeArmed_ = true;
}

Snapshot Lifecycle::snapshot(TimeMs now) const {
    Snapshot s;
    s.rotation = rotation_;
    if (state_ == AppState::Ready) {
        const TimeMs elapsed = now - readyStarted_;
        s.readyRemainingMs = elapsed >= config_.startConfirmMs ? 0 : config_.startConfirmMs - uint32_t(elapsed);
    }
    s.state = state_;
    s.stableFace = stableFace_;
    s.activeFace = activeFace_;
    s.displayOn = displayOn_;
    s.shakeArmed = shakeArmed_;
    s.durationMs = durationMs_;
    s.remainingMs = remaining(now);
    s.pauseElapsedMs = state_ == AppState::Paused ? boundedElapsed(now, pauseStarted_) : 0;
    s.alarmElapsedMs = state_ == AppState::Alarm ? boundedElapsed(now, alarmStarted_) : 0;
    s.alarmSoundActive = state_ == AppState::Alarm && config_.alarmEnabled &&
        now - alarmStarted_ < config_.alarmMs;
    s.completionVisible = state_ == AppState::Alarm && now - alarmStarted_ < config_.completionMs;
    s.revision = revision_;
    s.change = change_;
    return s;
}

} // namespace fliptick
