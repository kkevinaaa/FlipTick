#pragma once
#include <Lifecycle.h>
#include "../clock/WallClock.h"
#include "../config/Settings.h"
#include "../platform/SettingsStore.h"
#include "../output/Buzzer.h"
#include "../ui/UiController.h"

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
    Snapshot snapshot(TimeMs now) const { return lifecycle_.snapshot(now); }
    void resetSession(TimeMs now) { lifecycle_.begin(now); }
private:
    Settings settings_;
    SettingsStore store_;
    LoadResult loadResult_ = LoadResult::Defaults;
    Lifecycle lifecycle_;
    WallClock clock_;
    Buzzer buzzer_;
    UiController ui_;
};
}
