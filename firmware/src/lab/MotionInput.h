#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include <stddef.h>
#include <Lifecycle.h>
#include "TapDetector.h"
#include "ShakeDetector.h"
namespace fliptick {
class MotionInput {
public:
    bool begin();
    bool poll(TimeMs now);
    void inject(float x, float y, float z, TimeMs now);
    InputFrame input(TimeMs now, int up, int reading);
    float shakeFraction() const { return shakeDetector_.activeFraction(); }
    unsigned shakeReversals() const { return shakeDetector_.reversals(); }
    float tapVector() const { return tapDetector_.impact(); }
    unsigned tapPhase() const { return tapDetector_.phase(); }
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
    bool intConfigured = false;
    unsigned intThresholdMg = 768;
    bool setIntThresholdMg(unsigned mg);
    void discardWakeSample();
#if FLIPTICK_SHORT_TIMERS
    bool prepareWakeProbe();
    bool restoreWakeProbe();
#endif
#if FLIPTICK_BUS_BENCH
    InputFrame replayRaw(TimeMs now, int x, int y, int z) {
        const float v[3]={x/16384.0f,y/16384.0f,z/16384.0f};
        sample(v,now,true);return input(now,3,2);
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
    ShakeDetector shakeDetector_;
    bool sampled_ = false, activity_ = false, shake_ = false, tap_ = false;
    TimeMs lastPoll_ = 0, lastActivity_ = 0;
};
}
#endif
