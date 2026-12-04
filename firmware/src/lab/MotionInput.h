#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include <stddef.h>
#include <Lifecycle.h>
#include "TapDetector.h"
namespace fliptick {
class MotionInput {
public:
    bool begin();
    bool poll(TimeMs now);
    void inject(float x, float y, float z, TimeMs now);
    InputFrame input(TimeMs now, int up, int reading);
    void reset();
    void setTapThresholdMg(unsigned mg) { tapDetector_.setThresholdMg(mg); tap_=false; }
    void setActivitySensitivity(unsigned percent) { activityScale_=100.0f/percent; }
    int bindAxis(TimeMs now) const;
    bool fresh(TimeMs now) const { return sampled_ && now - lastSample < 300; }
    float g[3] = {}, calibrated[3] = {}, filtered[3] = {};
    int raw[3] = {};
    uint32_t samples = 0, errors = 0;
    TimeMs lastSample = 0, stableSince = 0;
    int axis = 0;
    FaceId candidate = FaceId::Unknown;
    bool available = false;
#if FLIPTICK_BUS_BENCH
    bool replayRaw(TimeMs now, int x, int y, int z) {
        const float v[3]={x/16384.0f,y/16384.0f,z/16384.0f};
        sample(v,now,true);return input(now,3,2).shake;
    }
    TimeMs trace[32] = {};
    uint8_t traceCount = 0, traceNext = 0;
#endif
private:
    bool read(uint8_t reg, uint8_t* values, size_t count);
    bool write(uint8_t reg, uint8_t value);
    void sample(const float* rawG, TimeMs now, bool applyCalibration);
    float activityScale_=1;
    TapDetector tapDetector_;
    bool sampled_ = false, activity_ = false, shake_ = false, peak_ = false, tap_ = false;
    uint8_t peaks_ = 0;
    TimeMs lastPoll_ = 0, lastActivity_ = 0, peakWindow_ = 0;
};
}
#endif
