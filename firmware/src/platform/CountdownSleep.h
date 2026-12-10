#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include <ArduinoJson.h>
#include <Lifecycle.h>

namespace fliptick {
class CountdownSleep {
public:
    void observe(TimeMs now,const Snapshot& state,const InputFrame& input);
    void touch(TimeMs now) { idleSince_=now; }
    bool due(TimeMs now) const { return counting_ && now-idleSince_>=uint64_t(idleSeconds)*1000; }
    bool run(TimeMs deadline);
    void publish(JsonDocument& doc) const;
    unsigned idleSeconds=build::kCountdownSleepIdleSeconds;
    uint32_t count=0;
    int error=0,cause=0,pinBefore=0,pinAfter=0;
    TimeMs enteredAt=0,wokeAt=0;
    int64_t sleptUs=0;
    uint32_t remainingBefore=0,remainingAfter=0;
    bool probe=false;
private:
    TimeMs idleSince_=0;
    FaceId lastFace_=FaceId::Unknown;
    DisplayRotation lastRotation_=DisplayRotation::Landscape;
    bool counting_=false;
};
}
#endif
