#pragma once
#include <stdint.h>

namespace fliptick {

// One monotonic clock; calendar corrections must never affect these timestamps.
using TimeMs = uint64_t;
constexpr uint16_t kTapMaxConfirmationMs = 200; // Pulse return up to 160ms, then 40ms near rest.
enum class AppState : uint8_t { Clock, Ready, Countdown, Paused, Alarm, Settings, Cancelled };
enum class DisplayRotation : uint8_t { Landscape, Portrait, LandscapeReverse, PortraitReverse, Unchanged = 255 };
enum class FaceId : uint8_t { Unknown, Face1, Face2, Face3, Face4, ScreenUp, ScreenDown };
enum class Change : uint8_t {
    Boot, SelectDuration, Start, Pause, Resume, Cancel, Complete,
    PauseExpired, AlarmFinished, OpenSettings, CloseSettings, CancelFinished
};

struct RuntimeConfig {
    uint32_t startConfirmMs = 5000;
    uint32_t faceDurationMs[4] = {300000, 600000, 1500000, 3600000};
    uint32_t screenOffMs = 60000;
    uint32_t maxPauseMs = 300000;
    uint32_t alarmMs = 5000;
    uint32_t completionMs = 5000;
    uint32_t settingsTimeoutMs = 60000;
    uint32_t shakeCooldownMs = 3000;
    uint32_t doubleTapMinMs = 180;
    uint32_t doubleTapMaxMs = 600;
    bool alarmEnabled = true;
};

// A stable face has ALREADY passed calibration/mapping/stability checks.
// An IRQ alone is not a shake. Coalesce one sampling interval into one frame.
// Call from loop(), never ISR. settled must follow activity in a later frame.
struct InputFrame {
    // Explicit display orientation, independent of timer face numbering.
    DisplayRotation rotation = DisplayRotation::Unchanged;
    FaceId stableFace = FaceId::Unknown; // Does not erase the last stable face.
    bool activity = false;
    bool tap = false; // One recognized pulse, never a sustained activity level.
    TimeMs tapStartedAt = 0; // Physical onset; zero falls back to the input frame time.
    bool poseUnstable = false; // Delay Ready confirmation until the face is stable.
    bool inputUnavailable = false; // Restart Ready after loss of fresh input.
    bool shake = false;
    bool settled = false;
    bool settingsActivity = false;
    bool settingsConnected = false; // Current level, not an edge.
    bool closeSettings = false;
    bool wakeOnly = false; // Consume the entire wake gesture without business actions.
};

struct Snapshot {
    DisplayRotation rotation = DisplayRotation::Landscape;
    uint32_t readyRemainingMs = 0;
    AppState state = AppState::Clock;
    FaceId stableFace = FaceId::Unknown;
    FaceId activeFace = FaceId::Unknown;
    FaceId repeatFace = FaceId::Unknown;
    uint32_t repeatDurationMs = 0;
    bool repeatAvailable = false;
    bool displayOn = true;
    bool shakeArmed = false;
    bool alarmSoundActive = false;
    bool alarmEnabled = true;
    bool soundNoticeActive = false; // Application-owned transient display feedback.
    bool completionVisible = false;
    uint32_t durationMs = 0;
    uint32_t remainingMs = 0;
    uint32_t pauseElapsedMs = 0;
    uint32_t alarmElapsedMs = 0;
    TimeMs cancelStartedMs = 0;
    uint32_t cancelledRemainingMs = 0;
    bool cancelledFromPause = false;
    uint32_t revision = 0;
    Change change = Change::Boot;
};

class Lifecycle {
public:
    explicit Lifecycle(RuntimeConfig config = RuntimeConfig{});
    void begin(TimeMs now);
    void step(TimeMs now, const InputFrame& input = InputFrame{});
    Snapshot snapshot(TimeMs now) const;
    // New durations apply only to future starts. Caller validates values.
    void configure(const RuntimeConfig& config) { config_ = config; }
    uint32_t screenOffMs() const { return config_.screenOffMs; }
    uint32_t completionMs() const { return config_.completionMs; }
    void setScreenOffMs(uint32_t milliseconds, TimeMs now) {
        config_.screenOffMs = milliseconds;
        touch(now);
    }
    void setAlarmEnabled(bool enabled) { config_.alarmEnabled = enabled; }
    bool takeSoundToggle() { const bool value = soundToggle_; soundToggle_ = false; return value; }
    void prepareSleep() { displayOn_=false;shakeArmed_=false;clearRepeatTap();waitingSoundTap_=false; }

private:
    bool advanceDeadlines(TimeMs now);
    void acceptFace(FaceId face, TimeMs now);
    void start(FaceId face, TimeMs now, Change change);
    void selectDuration(FaceId face, TimeMs now);
    void returnToClock(TimeMs now, Change change);
    void cancel(TimeMs now);
    void touch(TimeMs now);
    void announce(Change change);
    void clearRepeatTap();
    bool acceptRepeatTap(TimeMs now, const InputFrame& input);
    uint32_t remaining(TimeMs now) const;
    static bool isTimerFace(FaceId face);

    RuntimeConfig config_;
    AppState state_ = AppState::Clock;
    DisplayRotation rotation_ = DisplayRotation::Landscape;
    TimeMs readyStarted_ = 0;
    FaceId stableFace_ = FaceId::Unknown;
    FaceId handledFace_ = FaceId::Unknown;
    FaceId activeFace_ = FaceId::Unknown;
    TimeMs firstTapAt_ = 0;
    bool waitingSecondTap_ = false;
    bool waitingSoundTap_ = false, soundToggle_ = false;
    TimeMs firstSoundTapAt_ = 0;
    bool displayOn_ = true;
    bool shakeArmed_ = false;
    bool hasAcceptedShake_ = false;
    TimeMs countdownDeadline_ = 0;
    TimeMs pauseStarted_ = 0;
    TimeMs alarmStarted_ = 0;
    TimeMs cancelStarted_ = 0;
    bool cancelledFromPause_ = false;
    TimeMs lastActivity_ = 0;
    TimeMs lastSettingsActivity_ = 0;
    TimeMs lastShake_ = 0;
    uint32_t durationMs_ = 0;
    uint32_t frozenRemainingMs_ = 0;
    uint32_t revision_ = 0;
    Change change_ = Change::Boot;
};

} // namespace fliptick
