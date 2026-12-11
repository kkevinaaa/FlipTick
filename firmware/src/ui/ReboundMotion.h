#pragma once
#include <stdint.h>

namespace fliptick {
namespace rebound {
struct Sample {
    float position, velocity, acceleration; // per millisecond, per millisecond squared
    Sample(float p=0, float v=0, float a=0) : position(p), velocity(v), acceleration(a) {}
};

constexpr unsigned kDigitRiseMs = 470, kEntryRiseMs = 560;
inline unsigned crossMs(bool portrait) { return portrait ? 250 : 200; }
inline unsigned landMs(bool portrait) { return portrait ? 180 : 150; }
inline unsigned duration(unsigned riseMs, bool portrait) { return riseMs + crossMs(portrait) + landMs(portrait); }
inline float firstPixels(bool portrait) { return portrait ? 5 : 3; }
inline float secondPixels(bool portrait) { return portrait ? 2 : 1; }

// The last three levels of de Casteljau give position and both time derivatives.
inline Sample bezier(float* p, int degree, unsigned ms, unsigned age) {
    const float t = float(age) / ms;
    for (int n=degree; n>2; --n)
        for (int i=0; i<n; ++i) p[i] += (p[i+1]-p[i])*t;
    const float left = p[0] + (p[1]-p[0])*t, right = p[1] + (p[2]-p[1])*t;
    return {left + (right-left)*t, degree*(right-left)/ms,
            degree*(degree-1)*(p[2]-2*p[1]+p[0])/(ms*ms)};
}

// Excursions are signed in the direction of travel. They lie on opposite
// sides of the target. Adjacent spans share position, velocity and acceleration.
inline Sample sample(Sample from, float target, float first, float second,
                     unsigned riseMs, bool portrait, uint64_t age) {
    const unsigned cross = crossMs(portrait), land = landMs(portrait);
    if (age >= riseMs + cross + land) return {target};
    const float peak = target + first, opposite = target - second;
    const float peakAcceleration = 6*(opposite-peak)/(cross*cross);
    if (age < riseMs) {
        // From rest the first five controls coincide: v starts as t^4.
        // At the first peak v=0 and a matches the following cubic's initial a.
        const float tangent = from.velocity*riseMs/7;
        float p[] = {from.position, from.position+tangent,
                     from.position+2*tangent+from.acceleration*riseMs*riseMs/42,
                     from.position, from.position, peak+peakAcceleration*riseMs*riseMs/42, peak, peak};
        return bezier(p, 7, riseMs, age);
    }
    age -= riseMs;
    if (age < cross) {
        float p[] = {peak, peak, opposite, opposite};
        return bezier(p, 3, cross, age);
    }
    // The cubic ends with -peakAcceleration. The last three controls coincide
    // so the final frame meets static hold with zero velocity AND acceleration.
    float p[] = {opposite, opposite, opposite-peakAcceleration*land*land/20, target, target, target};
    return bezier(p, 5, land, age-cross);
}
}
}
