#pragma once
#include <Lifecycle.h>
#include <math.h>

namespace fliptick {
// A short displacement from a stationary vector baseline, then 40ms at rest.
class TapDetector {
public:
    void reset() { const float threshold=threshold_; *this=TapDetector{};threshold_=threshold; }
    void setThresholdMg(unsigned mg) {threshold_=mg/1000.0f;reset();}
    TimeMs onset() const {return lastTap_;}
    float impact() const {return impact_;}
    unsigned phase() const {return unsigned(phase_);}
    bool sample(const float* v,TimeMs now) {
        if(seen_ && (now<=lastSample_ || now-lastSample_>=150))reset();
        const float step=seen_?distance(v,previous_):0;
        for(int i=0;i<3;++i)previous_[i]=v[i];
        seen_=true;lastSample_=now;
        const float length=norm(v);
        if(!isfinite(length)) {reset();return false;}
        if(phase_==Phase::Settling) {
            impact_=0;
            if(length<=.65f || length>=1.35f || step>.07f) {quiet_=false;return false;}
            if(!quiet_ || distance(v,anchor_)>.08f) {
                quiet_=true;quietSince_=now;
                for(int i=0;i<3;++i)anchor_[i]=v[i];
            }
            if(now-quietSince_>=requiredQuiet_) {
                for(int i=0;i<3;++i)rest_[i]=v[i];
                phase_=Phase::Armed;departed_=false;
            }
            return false;
        }
        impact_=distance(v,rest_);
        if(phase_==Phase::Armed) {
            if(impact_>.08f && !departed_) {departed_=true;departSince_=now;}
            // Tolerate a short rising edge, but re-settle after sustained motion.
            if(departed_ && now-departSince_>60) {settle(300);return false;}
            if(impact_>threshold_) {
                if(hasTap_ && now-lastTap_<180) {settle(80);return false;}
                phase_=Phase::Pulse;pulseSince_=now;returning_=false;
            } else if(impact_<=.08f) {
                departed_=false;
                for(int i=0;i<3;++i)rest_[i]+=.02f*(v[i]-rest_[i]);
            }
            return false;
        }
        if(now-pulseSince_>kTapMaxConfirmationMs) {settle(300);return false;}
        // Requiring all three axes to return rejects changed poses, and 40ms
        // of quiet rejects a shake merely passing through rest for one sample.
        if(impact_<=.12f && step<=.12f && length>.65f && length<1.35f) {
            if(!returning_) {returning_=true;returnSince_=now;}
            if(now-returnSince_>=40) {
                lastTap_=pulseSince_;hasTap_=true;
                phase_=Phase::Armed;departed_=false;
                return true;
            }
        } else {
            returning_=false;
            if(now-pulseSince_>160)settle(300);
        }
        return false;
    }
private:
    enum class Phase {Settling,Armed,Pulse};
    static float norm(const float* v) {return sqrtf(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);}
    static float distance(const float* a,const float* b) {
        float sum=0;for(int i=0;i<3;++i)sum+=(a[i]-b[i])*(a[i]-b[i]);return sqrtf(sum);
    }
    void settle(unsigned quietMs) {phase_=Phase::Settling;quiet_=false;requiredQuiet_=quietMs;}
    Phase phase_=Phase::Settling;
    float threshold_=.25f,impact_=0,previous_[3]={},anchor_[3]={},rest_[3]={};
    bool seen_=false,quiet_=false,departed_=false,returning_=false,hasTap_=false;
    unsigned requiredQuiet_=80;
    TimeMs lastSample_=0,quietSince_=0,departSince_=0,pulseSince_=0,returnSince_=0,lastTap_=0;
};
}
