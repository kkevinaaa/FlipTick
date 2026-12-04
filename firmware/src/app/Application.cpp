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
    const Snapshot state = lifecycle_.snapshot(now);
    buzzer_.update(state);
    ui_.update(now, state, clock_.read(now));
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
