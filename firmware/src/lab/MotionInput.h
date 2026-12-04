#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include <stddef.h>
#include <Lifecycle.h>
namespace fliptick {
class MotionInput {
public:
    bool begin();
    bool poll(TimeMs now);
    void inject(float x, float y, float z, TimeMs now);
    InputFrame input(TimeMs now, int up, int reading);
    void reset();
    int bindAxis(TimeMs now) const;
    bool fresh(TimeMs now) const { return sampled_ && now - lastSample < 300; }
    float g[3] = {}, filtered[3] = {};
    int raw[3] = {};
    uint32_t samples = 0, errors = 0;
    TimeMs lastSample = 0, stableSince = 0;
    int axis = 0;
    FaceId candidate = FaceId::Unknown;
    bool available = false;
private:
    bool read(uint8_t reg, uint8_t* values, size_t count);
    bool write(uint8_t reg, uint8_t value);
    void sample(const float* v, TimeMs now);
    bool sampled_ = false, activity_ = false, shake_ = false, peak_ = false;
    uint8_t peaks_ = 0;
    TimeMs lastPoll_ = 0, lastActivity_ = 0, peakWindow_ = 0;
};
}
#endif
