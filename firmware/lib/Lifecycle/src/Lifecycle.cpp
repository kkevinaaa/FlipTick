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
    clearRepeatTap();
    waitingSoundTap_ = soundToggle_ = false;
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
    clearRepeatTap();
    state_ = AppState::Ready;
    activeFace_ = face;
    durationMs_ = frozenRemainingMs_ = config_.faceDurationMs[static_cast<uint8_t>(face) - 1];
    readyStarted_ = now;
    announce(Change::SelectDuration);
    touch(now);
}

void Lifecycle::start(FaceId face, TimeMs now, Change change) {
    // Ready owns the selected duration, including a completed round's duration.
    const uint32_t duration = durationMs_;
    if (duration == 0) return;
    activeFace_ = face;
    durationMs_ = frozenRemainingMs_ = duration;
    countdownDeadline_ = now + duration;
    state_ = AppState::Countdown;
    announce(change);
    touch(now);
}

void Lifecycle::returnToClock(TimeMs now, Change change) {
    if (change != Change::AlarmFinished) clearRepeatTap();
    state_ = AppState::Clock;
    activeFace_ = FaceId::Unknown;
    durationMs_ = frozenRemainingMs_ = 0;
    // Holding the same face after completion/cancellation must not restart it.
    handledFace_ = stableFace_;
    announce(change);
    touch(now);
}

void Lifecycle::cancel(TimeMs now) {
    cancelledFromPause_ = state_ == AppState::Paused;
    frozenRemainingMs_ = remaining(now); // Visual source only; the timer is stopped.
    clearRepeatTap();
    state_ = AppState::Cancelled;
    cancelStarted_ = now;
    handledFace_ = stableFace_;
    announce(Change::Cancel);
    touch(now);
}

bool Lifecycle::advanceDeadlines(TimeMs now) {
    bool changed = false;
    if (state_ == AppState::Countdown && now >= countdownDeadline_) {
        state_ = AppState::Alarm;
        waitingSecondTap_ = false;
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
    if (state_ == AppState::Cancelled && now - cancelStarted_ >= config_.completionMs) {
        returnToClock(now, Change::CancelFinished);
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
    // ScreenDown cancels Ready, but preserves active sessions.
}

void Lifecycle::clearRepeatTap() {
    waitingSecondTap_ = false;
    firstTapAt_ = 0;
}

bool Lifecycle::acceptRepeatTap(TimeMs now, const InputFrame& input) {
    // Clock-side quick start has no history requirement. During Alarm retain
    // the existing same-round shortcut before the completion page ends.
    const bool clockSide = state_ == AppState::Clock && isTimerFace(stableFace_);
    const bool alarmSide = state_ == AppState::Alarm && stableFace_ == activeFace_;
    if ((!clockSide && !alarmSide) || input.shake) {
        clearRepeatTap();
        return false;
    }
    if (input.inputUnavailable) {
        waitingSecondTap_ = false;
        return false;
    }
    if (state_ != AppState::Alarm && state_ != AppState::Clock) return false;
    // A valid second impact needs pulse recovery plus quiet confirmation. Compare
    // onset timestamps, while retaining the pair until that event can arrive.
    if (waitingSecondTap_ && now - firstTapAt_ > config_.doubleTapMaxMs + kTapMaxConfirmationMs)
        waitingSecondTap_ = false;
    if (!input.tap) return false;
    const TimeMs tapAt = input.tapStartedAt && input.tapStartedAt <= now ? input.tapStartedAt : now;
    if (waitingSecondTap_ && (tapAt < firstTapAt_ || tapAt-firstTapAt_ > config_.doubleTapMaxMs))
        waitingSecondTap_ = false;
    if (!waitingSecondTap_) {
        firstTapAt_ = tapAt;
        waitingSecondTap_ = true;
        return false;
    }
    // Ignore rebound edges without moving the first tap's timestamp.
    if (tapAt - firstTapAt_ < config_.doubleTapMinMs) return false;
    const FaceId face = stableFace_;
    const uint32_t duration = durationMs_;
    selectDuration(face, now);
    if (alarmSide) durationMs_ = frozenRemainingMs_ = duration;
    handledFace_ = stableFace_;
    return true;
}

void Lifecycle::step(TimeMs now, const InputFrame& input) {
    const bool offAtEntry = !displayOn_;
    if (input.rotation <= DisplayRotation::PortraitReverse && input.rotation != rotation_) {
        rotation_ = input.rotation;
        touch(now);
    }
    // Due business deadlines win over gestures in the same frame.
    const bool countdownExpired = state_ == AppState::Countdown && now >= countdownDeadline_;
    bool deadlineChanged = advanceDeadlines(now);
    if (state_ == AppState::Settings) {
        // Connection keeps the session alive, but does not keep OLED on.
        if (input.settingsConnected) lastSettingsActivity_ = now;
        if (now - lastSettingsActivity_ >= config_.settingsTimeoutMs) {
            returnToClock(now, Change::CloseSettings);
            deadlineChanged = true;
        }
    }
    // Keep FINISH visible; returnToClock() starts a fresh idle timeout.
    const bool showingCompletion = state_ == AppState::Cancelled || (state_ == AppState::Alarm &&
        now - alarmStarted_ < config_.completionMs);
    if (displayOn_ && !showingCompletion && now - lastActivity_ >= config_.screenOffMs) {
        displayOn_ = false;
        shakeArmed_ = false;
    }
    const bool wasOff = offAtEntry || !displayOn_;
    if (input.stableFace != FaceId::Unknown && input.stableFace <= FaceId::ScreenDown) {
        stableFace_ = input.stableFace;
    }
    if (input.activity || input.tap || input.shake) touch(now);
    if (input.wakeOnly || (wasOff && (input.activity || input.tap || input.shake))) {
        // Deadlines above still advance. Wake input never enters tap pairs,
        // cancels, pauses or changes settings; consume its settled pose too.
        clearRepeatTap();waitingSoundTap_=false;shakeArmed_=false;
        handledFace_=stableFace_;
        return;
    }
    const bool canShake = !wasOff && shakeArmed_ &&
        (!hasAcceptedShake_ || now - lastShake_ >= config_.shakeCooldownMs);
    bool consumedShake = false;
    if (!deadlineChanged && input.shake && canShake) {
        if (state_ == AppState::Ready || state_ == AppState::Countdown || state_ == AppState::Paused) {
            if (state_ == AppState::Ready) returnToClock(now, Change::Cancel);
            else cancel(now);
            consumedShake = true;
        } else if (state_ == AppState::Clock) {
            clearRepeatTap();
            state_ = AppState::Settings;
            lastSettingsActivity_ = now;
            handledFace_ = stableFace_;
            announce(Change::OpenSettings);
            touch(now);
            consumedShake = true;
        } else if (state_ == AppState::Settings) {
            returnToClock(now, Change::CloseSettings);
            consumedShake = true;
        }
        if (consumedShake) {
            lastShake_ = now;
            hasAcceptedShake_ = true;
        }
    }
    if (input.shake) shakeArmed_ = false;
    // Do not borrow an event from Countdown at the completion boundary. The
    // Alarm -> Clock boundary can carry the second tap of an existing pair.
    const bool repeated = acceptRepeatTap(now, countdownExpired ? InputFrame{} : input);
    if (state_ == AppState::Settings) {
        if (input.settingsActivity) {
            lastSettingsActivity_ = now;
            touch(now);
        }
        if (input.closeSettings) returnToClock(now, Change::CloseSettings);
        handledFace_ = stableFace_;
    } else if (state_ == AppState::Alarm || state_ == AppState::Cancelled || deadlineChanged || consumedShake || repeated) {
        handledFace_ = stableFace_;
    } else {
        acceptFace(stableFace_, now);
    }
    // Activity only wakes the display. A brief knock must not restart selection.
    // Unstable pose postpones confirmation; lost input requires a fresh wait.
    if (state_ == AppState::Ready && input.inputUnavailable) readyStarted_ = now;
    // Process a new face/cancel before confirming, including at the 5s boundary.
    if (state_ == AppState::Ready && !input.poseUnstable && !input.inputUnavailable &&
        now - readyStarted_ >= config_.startConfirmMs) {
        // If stability delayed confirmation, begin the FULL duration now.
        start(activeFace_, now, Change::Start);
        touch(now);
        advanceDeadlines(now);
    }
    // Clock + the already-confirmed screen-up face only. A first tap can wake
    // the OLED; tap-induced brief instability does not discard the pair.
    if (state_ != AppState::Clock || stableFace_ != FaceId::ScreenUp ||
        input.inputUnavailable || input.shake || deadlineChanged || consumedShake || repeated) {
        waitingSoundTap_ = false;
    } else {
        if (waitingSoundTap_ && now - firstSoundTapAt_ > config_.doubleTapMaxMs + kTapMaxConfirmationMs)
            waitingSoundTap_ = false;
        if (input.tap) {
            const TimeMs tapAt = input.tapStartedAt && input.tapStartedAt <= now ? input.tapStartedAt : now;
            if (waitingSoundTap_ && (tapAt < firstSoundTapAt_ || tapAt-firstSoundTapAt_ > config_.doubleTapMaxMs))
                waitingSoundTap_ = false;
            if (!waitingSoundTap_) { waitingSoundTap_ = true; firstSoundTapAt_ = tapAt; }
            else if (tapAt - firstSoundTapAt_ >= config_.doubleTapMinMs) {
                waitingSoundTap_ = false;
                soundToggle_ = true;
            }
        }
    }
    if (input.settled && !input.activity && !input.tap && !input.shake && displayOn_) shakeArmed_ = true;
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
    s.repeatAvailable = (state_ == AppState::Clock && isTimerFace(stableFace_)) ||
        (state_ == AppState::Alarm && stableFace_ == activeFace_);
    s.repeatFace = s.repeatAvailable ? stableFace_ : FaceId::Unknown;
    s.repeatDurationMs = s.repeatAvailable ? (state_ == AppState::Alarm ? durationMs_ :
        config_.faceDurationMs[static_cast<uint8_t>(stableFace_) - 1]) : 0;
    s.displayOn = displayOn_;
    s.shakeArmed = shakeArmed_;
    s.durationMs = durationMs_;
    s.remainingMs = remaining(now);
    s.pauseElapsedMs = state_ == AppState::Paused ? boundedElapsed(now, pauseStarted_) : 0;
    s.alarmElapsedMs = state_ == AppState::Alarm ? boundedElapsed(now, alarmStarted_) : 0;
    s.alarmSoundActive = state_ == AppState::Alarm && config_.alarmEnabled &&
        now - alarmStarted_ < config_.alarmMs;
    s.alarmEnabled = config_.alarmEnabled;
    s.completionVisible = state_ == AppState::Alarm && now - alarmStarted_ < config_.completionMs;
    s.cancelStartedMs = cancelStarted_;
    s.cancelledRemainingMs = state_ == AppState::Cancelled ? frozenRemainingMs_ : 0;
    s.cancelledFromPause = state_ == AppState::Cancelled && cancelledFromPause_;
    s.revision = revision_;
    s.change = change_;
    return s;
}

} // namespace fliptick
