#pragma once
#include <Lifecycle.h>
#include <math.h>

namespace fliptick {
// Sustained motion, not three isolated impacts. Thresholds await new hardware trials.
class ShakeDetector {
public:
    void reset() {
        next_=count_=reversals_=0;seen_=quiet_=latched_=peak_=false;
        last_=quietSince_=0;fraction_=0;
    }
    float activeFraction() const { return fraction_; }
    unsigned reversals() const { return reversals_; }
    bool sample(const float* g, const float* gravity, TimeMs now) {
        if (seen_ && (now <= last_ || now-last_ >= 150)) reset();
        seen_=true;last_=now;
        float length=0;
        for(int i=0;i<3;++i)length+=g[i]*g[i];
        length=sqrtf(length);
        if(!isfinite(length)) { reset();return false; }
        const float deviation=fabsf(length-1);
        const bool active=deviation>.15f, peak=deviation>.65f;
        if(active)quiet_=false;
        else {
            if(!quiet_) {quiet_=true;quietSince_=now;}
            if(now-quietSince_>=200) {count_=0;latched_=false;}
        }
        Sample& item=history_[next_];item.at=now;item.active=active;
        item.peak=peak && !peak_;
        for(int i=0;i<3;++i)item.linear[i]=g[i]-gravity[i];
        peak_=peak;next_=(next_+1)%64;if(count_<64)++count_;
        unsigned n=0,activeCount=0,peaks=0;float energy[3]={};
        TimeMs first=now,firstPeak=0,lastPeak=0;
        for(unsigned j=0;j<count_;++j) {
            const Sample& s=history_[(next_+64-count_+j)%64];
            if(now-s.at>900)continue;
            if(s.peak) {if(!peaks)firstPeak=s.at;lastPeak=s.at;++peaks;}
            if(now-s.at>600)continue;
            if(!n)first=s.at;++n;if(s.active)++activeCount;
            for(int i=0;i<3;++i)energy[i]+=s.linear[i]*s.linear[i];
        }
        fraction_=n?float(activeCount)/n:0;reversals_=0;
        int strongest=0;for(int i=1;i<3;++i)if(energy[i]>energy[strongest])strongest=i;
        int sign=0;TimeMs edge=0;
        for(unsigned j=0;j<count_;++j) {
            const Sample& s=history_[(next_+64-count_+j)%64];
            if(now-s.at>600)continue;
            const float v=s.linear[strongest];
            const int next=v>.18f?1:(v<-.18f?-1:0);
            if(!next)continue;
            if(!sign) {sign=next;edge=s.at;}
            else if(next!=sign && s.at-edge>=60) {++reversals_;sign=next;edge=s.at;}
        }
        if(latched_ || n<25 || now-first<550 || fraction_<.55f ||
           peaks<3 || lastPeak-firstPeak<250 || reversals_<2)return false;
        latched_=true;return true;
    }
private:
    struct Sample {TimeMs at=0;float linear[3]={};bool active=false,peak=false;};
    Sample history_[64];
    unsigned next_=0,count_=0,reversals_=0;
    bool seen_=false,quiet_=false,latched_=false,peak_=false;
    TimeMs last_=0,quietSince_=0;
    float fraction_=0;
};
}
