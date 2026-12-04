#pragma once
#include <Lifecycle.h>

namespace fliptick {
struct ClockReading {
    bool valid = false;
    int64_t epochSeconds = 0;
};

class WallClock {
public:
    // In-memory time base only. A future RTC adapter must validate its source
    // and persist successful time sync to the RTC separately.
    bool setTime(int64_t epochSeconds, TimeMs now) {
        // Deliberate software range: 2000-01-01 through 2099-12-31 UTC.
        if (epochSeconds < 946684800LL || epochSeconds > 4102444799LL) return false;
        epoch_ = epochSeconds;
        since_ = now;
        valid_ = true;
        return true;
    }
    void invalidate() { valid_ = false; }
    ClockReading read(TimeMs now) const {
        ClockReading result;
        result.valid = valid_ && now >= since_;
        if (result.valid) {
            result.epochSeconds = epoch_ + int64_t((now - since_) / 1000);
            if (result.epochSeconds > 4102444799LL) result = ClockReading{};
        }
        return result;
    }
private:
    bool valid_ = false;
    int64_t epoch_ = 0;
    TimeMs since_ = 0;
};
}
