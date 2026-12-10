#pragma once
#include <Lifecycle.h>
#include "../clock/WallClock.h"
#include "../config/Settings.h"
#include "../platform/SettingsStore.h"
#include "../output/Buzzer.h"
#include "../ui/UiController.h"
#include "../config/BuildConfig.h"

namespace fliptick {
enum class SaveResult : uint8_t { Saved, Unchanged, Invalid, NotInSettings, StorageFailed };
class Application {
public:
    explicit Application(UiBackend& backend) : ui_(backend) {}
    void begin(TimeMs now);
    void update(TimeMs now, const InputFrame& input);
    // Future transport invokes these from the main task, never callbacks/ISR.
    SaveResult saveSettings(const Settings& candidate, TimeMs now);
    bool setRuntimeClock(int64_t epochSeconds, TimeMs now) { return clock_.setTime(epochSeconds, now); }
    void invalidateClock() { clock_.invalidate(); }
    const Settings& settings() const { return settings_; }
    LoadResult settingsLoadResult() const { return loadResult_; }
    Snapshot snapshot(TimeMs now) const {
        Snapshot s = lifecycle_.snapshot(now);
        s.soundNoticeActive = s.state == AppState::Clock && now < soundNoticeUntil_;
        return s;
    }
    void resetSession(TimeMs now) { lifecycle_.begin(now); soundNoticeUntil_ = 0; }
    SaveResult setSoundVolume(uint8_t volume, TimeMs now) {
        return saveSound(settings_.alarmEnabled, volume, now, false);
    }
    bool buzzerAvailable() const { return buzzer_.available(); }
    bool buzzerOn() const { return buzzer_.on(); }
    uint8_t buzzerDuty() const { return buzzer_.duty(); }
    uint32_t buzzerPulses() const { return buzzer_.pulses(); }
    bool soundStorageError() const { return soundStorageError_; }
    // Lab display override: applies immediately, without changing persisted settings.
    bool setScreenOffSeconds(uint32_t seconds, TimeMs now) {
        if (seconds < 5 || seconds > 60) return false;
        lifecycle_.setScreenOffMs(seconds * 1000, now);
        return true;
    }
    uint32_t screenOffSeconds() const { return lifecycle_.screenOffMs() / 1000; }
    uint32_t completionSeconds() const { return lifecycle_.completionMs() / 1000; }
#if FLIPTICK_BUS_BENCH
    void setBenchDuration(uint32_t milliseconds) {
        auto c=runtimeConfig(settings_,build::kShortTimers);
        for(auto& duration:c.faceDurationMs)duration=milliseconds;
        c.alarmEnabled=false; // Visual completion probe; never persist sound changes.
        lifecycle_.configure(c);
    }
    void setBenchPresets() {
        auto c=runtimeConfig(settings_,build::kShortTimers);
        c.faceDurationMs[0]=300000;c.faceDurationMs[1]=600000;
        c.faceDurationMs[2]=1500000;c.faceDurationMs[3]=3600000;
        c.alarmEnabled=false;lifecycle_.configure(c);
    }
#endif
    void prepareSleep(TimeMs now) {
        lifecycle_.prepareSleep();
        ui_.update(now,snapshot(now),clock_.read(now));
    }
private:
    SaveResult saveSound(bool enabled, uint8_t volume, TimeMs now, bool feedback);
    TimeMs soundNoticeUntil_ = 0;
    bool soundStorageError_ = false;
    Settings settings_;
    SettingsStore store_;
    LoadResult loadResult_ = LoadResult::Defaults;
    Lifecycle lifecycle_;
    WallClock clock_;
    Buzzer buzzer_;
    UiController ui_;
};
}
