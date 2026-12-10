#pragma once
#include <Lifecycle.h>
#include <math.h>
#include <stdlib.h>

namespace fliptick {
// Lab-local until physical validation: a clock-only gesture, independent of
// the six-face classifier. Angles below are tilt from screen-up flat (0 deg).
// A screen normal 60 deg above a level table means 30 deg of tilt here.
class ClockTilt {
public:
    static constexpr float kTriggerDegrees = 30;
    static constexpr float kResetDegrees = 20;
    static constexpr float kSideLimitDegrees = 60;
    static constexpr TimeMs kStableMs = 250;
    static constexpr TimeMs kResetStableMs = 100;

    void reset() { armed_ = flatPending_ = pending_ = false; candidate_ = -1; angle_ = -1; }
    DisplayRotation update(TimeMs now, bool enabled, const float* gravity, int up, int reading) {
        if (!enabled || !validAxes(up, reading)) { reset(); return DisplayRotation::Unchanged; }
        float length = 0;
        for (int i=0;i<3;++i) {
            if (!isfinite(gravity[i])) { reset(); return DisplayRotation::Unchanged; }
            length += gravity[i]*gravity[i];
        }
        length = sqrtf(length);
        if (length < .1f) { reset(); return DisplayRotation::Unchanged; }
        const float vertical = component(gravity,up);
        const float forward = component(gravity,reading);
        int u[3]={},r[3]={};u[abs(up)-1]=up>0?1:-1;r[abs(reading)-1]=reading>0?1:-1;
        const float left = gravity[0]*(u[1]*r[2]-u[2]*r[1]) +
            gravity[1]*(u[2]*r[0]-u[0]*r[2]) + gravity[2]*(u[0]*r[1]-u[1]*r[0]);
        angle_ = atan2f(hypotf(forward,left),vertical) * 57.295779513f;
        if (angle_ <= kResetDegrees) {
            candidate_ = -1; pending_ = false;
            if (!flatPending_) { flatPending_=true; flatSince_=now; }
            if (now-flatSince_ >= kResetStableMs) armed_=true;
            return DisplayRotation::Unchanged;
        }
        flatPending_=false;
        // At 60 degrees leave selection to the original side-face classifier.
        const float strongest=fmaxf(fabsf(forward),fabsf(left));
        const float weakest=fminf(fabsf(forward),fabsf(left));
        if (!armed_ || angle_ < kTriggerDegrees || angle_ >= kSideLimitDegrees ||
            strongest < weakest*1.25f) {
            candidate_=-1; pending_=false; return DisplayRotation::Unchanged;
        }
        const int next = fabsf(forward)>=fabsf(left) ? (forward>=0?0:2) : (left>=0?3:1);
        if (!pending_ || candidate_ != next) { candidate_=next; candidateSince_=now; pending_=true; }
        if (now-candidateSince_ < kStableMs) return DisplayRotation::Unchanged;
        armed_=false;pending_=false;
        return DisplayRotation(next);
    }
    float angle() const { return angle_; }
    int candidate() const { return candidate_; }
    bool armed() const { return armed_; }
private:
    static bool validAxes(int up,int reading) {
        return up && reading && abs(up)<=3 && abs(reading)<=3 && abs(up)!=abs(reading);
    }
    static float component(const float* v,int axis) { return v[abs(axis)-1]*(axis>0?1:-1); }
    bool armed_=false,flatPending_=false,pending_=false;
    int candidate_=-1;
    float angle_=-1;
    TimeMs flatSince_=0,candidateSince_=0;
};
}
