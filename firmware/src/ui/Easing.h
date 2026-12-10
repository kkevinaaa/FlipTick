#pragma once

namespace fliptick {
namespace easing {
// Callers supply normalized progress in [0, 1]. Multiplication avoids powf.
inline float easeOutQuart(float t) {
    const float u=1-t, squared=u*u;
    return 1-squared*squared;
}
inline float easeInOutQuart(float t) {
    const float u=t<.5f?t:1-t, squared=u*u;
    const float edge=8*squared*squared;
    return t<.5f?edge:1-edge;
}
// One smooth fourth-degree pulse in the final 45%, zero slope at both ends.
// Keep opacity on the base curve; only spatial motion receives this pulse.
inline float landingPulse(float t) {
    if(t<=.55f || t>=1)return 0;
    const float u=(t-.55f)/.45f, v=1-u;
    return 16*u*u*v*v;
}
constexpr float kDigitReboundPx=2.0f;
constexpr float kLayoutRebound=.06f;
}
}
