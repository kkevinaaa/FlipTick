#include "Application.h"
#include "../config/BuildConfig.h"

namespace fliptick {
void Application::begin(TimeMs now) {
    loadResult_ = store_.load(settings_);
    lifecycle_.configure(runtimeConfig(settings_, build::kShortTimers));
    lifecycle_.begin(now);
    clock_.invalidate();
    buzzer_.begin();
    ui_.begin();
}
void Application::update(TimeMs now, const InputFrame& input) {
    lifecycle_.step(now, input);
    if (lifecycle_.takeSoundToggle()) saveSound(!settings_.alarmEnabled, settings_.soundVolume, now, true);
    const Snapshot state = snapshot(now);
    if (state.state != AppState::Clock) soundNoticeUntil_ = 0;
    buzzer_.update(state, settings_.soundVolume);
    ui_.update(now, state, clock_.read(now));
}
SaveResult Application::saveSound(bool enabled, uint8_t volume, TimeMs now, bool feedback) {
    Settings candidate = settings_;
    candidate.alarmEnabled = enabled;
    candidate.soundVolume = volume;
    if (!validSettings(candidate)) return SaveResult::Invalid;
    if (sameSettings(settings_, candidate) && loadResult_ == LoadResult::Loaded) return SaveResult::Unchanged;
    if (!store_.save(candidate)) { soundStorageError_ = true; return SaveResult::StorageFailed; }
    settings_ = candidate;
    loadResult_ = LoadResult::Loaded;
    soundStorageError_ = false;
    lifecycle_.setAlarmEnabled(enabled); // Keep active deadlines and Lab overrides.
    if (feedback) soundNoticeUntil_ = now + build::kSoundNoticeMs;
    return SaveResult::Saved;
}
SaveResult Application::saveSettings(const Settings& candidate, TimeMs now) {
    if (!validSettings(candidate)) return SaveResult::Invalid;
    if (lifecycle_.snapshot(now).state != AppState::Settings) return SaveResult::NotInSettings;
    InputFrame activity;
    activity.settingsActivity = true;
    lifecycle_.step(now, activity);
    if (lifecycle_.snapshot(now).state != AppState::Settings) return SaveResult::NotInSettings;
    if (sameSettings(settings_, candidate) && loadResult_ == LoadResult::Loaded) return SaveResult::Unchanged;
    if (!store_.save(candidate)) return SaveResult::StorageFailed;
    settings_ = candidate;
    lifecycle_.configure(runtimeConfig(settings_, build::kShortTimers));
    loadResult_ = LoadResult::Loaded;
    return SaveResult::Saved;
}
}
