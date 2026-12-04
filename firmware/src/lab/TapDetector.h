#pragma once
#include <Lifecycle.h>
#include <math.h>

namespace fliptick {
// Experimental software detector for the existing 50 Hz stream. It emits one
// edge after a short pulse returns to rest; no sensor interrupt configuration.
class TapDetector {
public:
    void reset() { const float threshold = threshold_; *this = TapDetector{}; threshold_ = threshold; }
    void setThresholdMg(unsigned mg) { threshold_ = mg / 1000.0f; reset(); }
    bool sample(const float* g, TimeMs now) {
        if (seen_ && now - lastSample_ >= 150) reset();
        seen_ = true;
        lastSample_ = now;
        const float length = sqrtf(g[0]*g[0] + g[1]*g[1] + g[2]*g[2]);
        const float deviation = fabsf(length - 1.0f);
        if (!isfinite(length)) { reset(); return false; }
        if (pulsing_) {
            if (now - pulseSince_ > 120) {
                pulsing_ = quiet_ = false;
                return false;
            }
            if (deviation > .08f) return false;
            pulsing_ = false;
            quiet_ = true;
            quietSince_ = now;
            const float dot = g[0]*rest_[0] + g[1]*rest_[1] + g[2]*rest_[2];
            const bool sameDirection = length > .1f && dot / length > .94f;
            if (sameDirection) { lastTap_ = now; hasTap_ = true; }
            return sameDirection;
        }
        if (deviation > threshold_) {
            if (quiet_ && now - quietSince_ >= 80 &&
                (!hasTap_ || now - lastTap_ >= 180)) {
                pulsing_ = true;
                pulseSince_ = now;
            }
            quiet_ = false;
        } else if (deviation <= .08f) {
            // A changing direction must settle again before it can arm a tap.
            const float dot = g[0]*rest_[0] + g[1]*rest_[1] + g[2]*rest_[2];
            if (!quiet_ || dot / length < .98f) { quiet_ = true; quietSince_ = now; }
            for (int i = 0; i < 3; ++i) rest_[i] = g[i] / length;
        } else {
            quiet_ = false;
        }
        return false;
    }
private:
    float threshold_ = .25f;
    bool seen_ = false, quiet_ = false, pulsing_ = false, hasTap_ = false;
    TimeMs lastSample_ = 0, quietSince_ = 0, pulseSince_ = 0, lastTap_ = 0;
    float rest_[3] = {};
};
}
