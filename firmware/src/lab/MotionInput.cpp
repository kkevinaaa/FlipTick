#include "MotionInput.h"
#if FLIPTICK_LAB
#include "../config/BoardConfig.h"
#include "../config/MotionCalibration.h"
#include "IntCapture.h"
#include <Wire.h>
#include <math.h>
namespace fliptick {
bool MotionInput::read(uint8_t reg, uint8_t* values, size_t count) {
    Wire.beginTransmission(board::kAccelerometerAddress);
    Wire.write(count > 1 ? uint8_t(reg | 0x80) : reg);
    if (Wire.endTransmission(false) || Wire.requestFrom(uint16_t(board::kAccelerometerAddress), count, true) != count) {
        ++errors; return false;
    }
    for (size_t i=0; i<count; ++i) values[i] = Wire.read();
    return true;
}
bool MotionInput::write(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(board::kAccelerometerAddress); Wire.write(reg); Wire.write(value);
    if (Wire.endTransmission()) { ++errors; return false; }
    uint8_t actual = 0;
    if (!read(reg, &actual, 1)) return false;
    if (actual != value) { ++errors; return false; }
    return true;
}
bool MotionInput::begin() {
    uint8_t id=0, version=0, ctrl0=0;
    // 50Hz normal +/-2g, BDU. HPF is routed only to AOI1, never to XYZ.
    available = read(0x0f,&id,1) && read(0x70,&version,1) && id==0x11 && version==0x28 &&
        write(0x20,7) && read(0x1f,&ctrl0,1) && write(0x1f,ctrl0 & ~0x73) &&
        write(0x21,0) && write(0x22,0) && write(0x23,0x80) && write(0x24,0) &&
        write(0x25,0) && write(0x2e,0) && write(0x20,0x47);
    intConfigured = false;
    if (available) {
        beginIntCapture();
        uint8_t reference = 0;
        intConfigured = write(0x30,kIntMotionConfig) && write(0x32,kIntThresholdSteps) &&
            write(0x33,kIntDuration) && write(0x21,kIntHpfControl) &&
            read(0x26,&reference,1) && write(0x22,0x40);
        if(intConfigured)intThresholdMg=unsigned(kIntThresholdSteps)*16;
    }
    reset(); return available;
}
void MotionInput::reset() {
    sampled_=activity_=shake_=false; axis=0; candidate=FaceId::Unknown;
    tap_=false; tapDetector_.reset();shakeDetector_.reset();
    stableSince=lastActivity_=0;
}
bool MotionInput::setIntThresholdMg(unsigned mg) {
    if (!available || !intConfigured || mg<16 || mg>2032 || mg%16) return false;
    if (!write(0x32,mg/16)) {
        intConfigured=write(0x32,intThresholdMg/16);
        return false;
    }
    intThresholdMg=mg;
    return true;
}
void MotionInput::discardWakeSample() {
    uint8_t discarded[6];read(0x28,discarded,6);reset();
}
#if FLIPTICK_SHORT_TIMERS
bool MotionInput::prepareWakeProbe() {
    uint8_t discarded[6];
    if(!write(0x20,7)||!read(0x28,discarded,6)||!write(0x22,0x10)||!write(0x20,0x17))return false;
    const uint32_t started=millis();
    while(!digitalRead(board::kAccelerometerIntPin)&&millis()-started<1000)delay(1);
    return digitalRead(board::kAccelerometerIntPin)&&read(0x28,discarded,6);
}
bool MotionInput::restoreWakeProbe() {
    const bool ok=write(0x22,0x40)&&write(0x20,0x47);
    intConfigured=ok;return ok;
}
#endif
bool MotionInput::poll(TimeMs now) {
    if (!available || now-lastPoll_<5) return false;
    lastPoll_=now;
    uint8_t status=0, bytes[6];
    if (!read(0x27,&status,1)) { axis=0; stableSince=now; return false; }
    if (!(status & 8)) return false;
    if (!read(0x28,bytes,6)) { axis=0; stableSince=now; return false; }
    float v[3];
    for (int i=0;i<3;++i) { raw[i]=int16_t(uint16_t(bytes[2*i]) | uint16_t(bytes[2*i+1])<<8); v[i]=raw[i]/16384.0f; }
    sample(v,now,true);
#if FLIPTICK_BUS_BENCH
    trace[traceNext]=now;traceNext=(traceNext+1)%32;
    if(traceCount<32)++traceCount;
#endif
    return true;
}
void MotionInput::inject(float x,float y,float z,TimeMs now) {
    float v[3]={x,y,z}; for(int i=0;i<3;++i) raw[i]=lroundf(v[i]*16384);
    sample(v,now,false);
}
void MotionInput::sample(const float* rawG, TimeMs now, bool applyCalibration) {
    float v[3];
    for(int i=0;i<3;++i) { g[i]=rawG[i]; v[i]=applyCalibration?motionCalibration::correct(rawG[i],i):rawG[i]; }
    tap_ |= tapDetector_.sample(v,now);
    const bool continuity = sampled_ && now-lastSample<300;
    float delta=0, magnitude=0;
    for(int i=0;i<3;++i) { delta+=(v[i]-calibrated[i])*(v[i]-calibrated[i]); magnitude+=v[i]*v[i]; }
    magnitude=sqrtf(magnitude); delta=sqrtf(delta);
    const float dt=continuity?float(now-lastSample):0;
    const float alpha=continuity?dt/(150.0f+dt):1;
    for(int i=0;i<3;++i) { calibrated[i]=v[i]; filtered[i]+=alpha*(v[i]-filtered[i]); }
    const bool activeNow=continuity && (delta>.12f*activityScale_ || fabsf(magnitude-1)>.25f*activityScale_);
    activity_|=activeNow; // Page-boundary reads may precede the next business loop.
    if(activeNow) lastActivity_=now;
    shake_ |= shakeDetector_.sample(v,filtered,now);
    int next=0, strongest=0;
    for(int i=1;i<3;++i) if(fabsf(filtered[i])>fabsf(filtered[strongest])) strongest=i;
    float length=sqrtf(filtered[0]*filtered[0]+filtered[1]*filtered[1]+filtered[2]*filtered[2]);
    if(magnitude>.65f && magnitude<1.35f && length>.1f && fabsf(filtered[strongest])/length>.88f && !activeNow)
        next=(strongest+1)*(filtered[strongest]>=0?1:-1);
    if(!continuity || next!=axis) { axis=next; stableSince=now; }
    lastSample=now; sampled_=true; ++samples;
}
int MotionInput::bindAxis(TimeMs now) const { return fresh(now) && axis && now-stableSince>=500 ? axis : 0; }
InputFrame MotionInput::input(TimeMs now,int up,int reading) {
    InputFrame result;
    result.inputUnavailable = !fresh(now);
    result.poseUnstable = !fresh(now) || !axis || now-stableSince<250;
    candidate=FaceId::Unknown;
    if(!fresh(now)) { axis=0; stableSince=now; tap_=false; tapDetector_.reset();shakeDetector_.reset(); return result; }
    result.activity=activity_ || tap_; result.shake=shake_; result.tap=tap_;
    if(tap_)result.tapStartedAt=tapDetector_.onset();
    activity_=shake_=tap_=false;
    result.settled=axis && now-lastActivity_>=400;
    if(!up || !reading || !axis) return result;
    if(axis==up) candidate=FaceId::ScreenUp;
    else if(axis==-up) candidate=FaceId::ScreenDown;
    else {
        int u[3]={},r[3]={}; u[abs(up)-1]=up>0?1:-1; r[abs(reading)-1]=reading>0?1:-1;
        int cross[3]={u[1]*r[2]-u[2]*r[1],u[2]*r[0]-u[0]*r[2],u[0]*r[1]-u[1]*r[0]};
        int side=0; for(int i=0;i<3;++i) if(cross[i]) side=(i+1)*cross[i];
        const int sides[4]={reading,side,-reading,-side};
        // up x reading points to the screen's LEFT. When that edge is up,
        // compensate with U8g2 R3 (counter-clockwise), not R1.
        for(int i=0;i<4;++i) if(axis==sides[i]) { candidate=FaceId(i+1); if(now-stableSince>=250) result.rotation=DisplayRotation((4-i)%4); }
    }
    if(now-stableSince>=250) result.stableFace=candidate;
    return result;
}
}
#endif
