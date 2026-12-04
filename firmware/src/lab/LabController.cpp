#include "LabController.h"
#if FLIPTICK_LAB
#include <Arduino.h>
#include <Preferences.h>
#include <math.h>
namespace fliptick {
namespace {
const char* stateName(AppState s) {
    switch(s) {
    case AppState::Ready:return "Ready"; case AppState::Countdown:return "Countdown";
    case AppState::Paused:return "Paused"; case AppState::Alarm:return "Alarm";
    case AppState::Settings:return "Settings"; default:return "Clock";
    }
}
}
void LabController::begin(TimeMs now) {
    physical_.begin();
    Preferences prefs;
    if(prefs.begin("fliptick-lab",true)) {
        int binding[2]={};
        if(prefs.getBytesLength("binding")==sizeof(binding) && prefs.getBytes("binding",binding,sizeof(binding))==sizeof(binding)) { up_=binding[0];reading_=binding[1]; }
        prefs.end();
    }
    if(up_<-3 || up_>3 || reading_<-3 || reading_>3 || (!up_ && reading_) || (up_ && abs(up_)==abs(reading_))) up_=reading_=0;
    rateSince_=now; oled_.setRefreshHz(oledHz_);
}
bool LabController::enqueue(JsonDocument& doc) {
    if(tx_.length()-sent_+measureJson(doc)+1>8192) { ++dropped_;return false; }
    if(sent_) { tx_.remove(0,sent_);sent_=0; }
    serializeJson(doc,tx_); tx_+='\n'; return true;
}
void LabController::flush() {
    if(!Serial) { tx_="";sent_=0;return; }
    if(sent_>=tx_.length()) { tx_="";sent_=0;return; }
    int count=Serial.availableForWrite();
    if(count<=0)return;
    count=min(count,128);count=min(count,int(tx_.length()-sent_));
    sent_+=Serial.write(reinterpret_cast<const uint8_t*>(tx_.c_str()+sent_),count);
}
void LabController::command(const char* line,TimeMs now) {
    StaticJsonDocument<768> request;
    StaticJsonDocument<384> ack;
    ack["type"]="ack"; ack["protocol"]="fliptick-lab-v1";
    const auto error=deserializeJson(request,line);
    ack["id"]=request["id"] | 0;
    const char* problem=nullptr;
    const char* cmd=request["cmd"] | "";
    if(error) problem="invalid_json";
    else if(!strcmp(cmd,"hello")) {}
    else if(!strcmp(cmd,"mode")) {
        const char* mode=request["value"] | "";
        if(strcmp(mode,"real") && strcmp(mode,"sim")) problem="invalid_mode";
        else { real_=!strcmp(mode,"real");app_.resetSession(now);physical_.reset();simulated_.reset();event_=InputFrame{}; vector_[0]=vector_[1]=0;vector_[2]=1; }
    } else if(!strcmp(cmd,"reset")) { app_.resetSession(now);physical_.reset();simulated_.reset(); }
    else if(!strcmp(cmd,"vector")) {
        if(real_) problem="simulation_only";
        else {
            JsonArray a=request["value"].as<JsonArray>(); bool valid=a.size()==3;
            float v[3]={};
            for(int i=0;i<3 && valid;++i) { valid=a[i].is<float>();v[i]=a[i].as<float>();valid=valid&&isfinite(v[i])&&fabsf(v[i])<=8; }
            if(!valid)problem="invalid_vector";else for(int i=0;i<3;++i)vector_[i]=v[i];
        }
    } else if(!strcmp(cmd,"action")) {
        if(real_)problem="simulation_only";
        else {
            const char* action=request["value"] | "";
            if(!strcmp(action,"tap"))event_.activity=true;
            else if(!strcmp(action,"shake"))event_.shake=true;
            else if(!strcmp(action,"settled"))event_.settled=true;
            else if(!strcmp(action,"exit"))event_.closeSettings=true;
            else problem="invalid_action";
        }
    } else if(!strcmp(cmd,"bind")) {
        const char* kind=request["value"] | "";
        int axis=physical_.bindAxis(now);
        if(!real_)problem="real_only";
        else if(!axis)problem="hold_still";
        else if(strcmp(kind,"up") && strcmp(kind,"reading"))problem="invalid_binding";
        else if(!strcmp(kind,"reading") && (!up_ || abs(axis)==abs(up_)))problem="place_on_side";
        else {
            const int nextUp=!strcmp(kind,"up")?axis:up_;
            const int nextRead=!strcmp(kind,"up")?0:axis;
            Preferences prefs;
            // One blob prevents half-written two-axis calibration.
            int binding[2]={nextUp,nextRead};
            bool saved=prefs.begin("fliptick-lab",false);
            if(saved) { saved=prefs.putBytes("binding",binding,sizeof(binding))==sizeof(binding);prefs.end(); }
            if(!saved)problem="storage_failed";
            else { up_=nextUp;reading_=nextRead;app_.resetSession(now);physical_.reset(); }
        }
    } else if(!strcmp(cmd,"rates")) {
        int a=request["oled"] | 0,b=request["mirror"] | 0;
        if(a<1||a>20||b<1||b>5)problem="invalid_rates";
        else { oledHz_=a;mirrorHz_=b;oled_.setRefreshHz(a); }
    } else if(!strcmp(cmd,"clock")) {
        if(!request["epoch"].is<int64_t>() || !app_.setRuntimeClock(request["epoch"].as<int64_t>(),now))problem="invalid_time";
    } else problem="unknown_command";
    ack["ok"]=problem==nullptr;
    if(problem)ack["error"]=problem;
    enqueue(ack);
}
InputFrame LabController::poll(TimeMs now) {
    flush(); physical_.poll(now);
    int budget=64;
    while(budget-- && Serial.available()) {
        char c=Serial.read();
        if(c=='\n') { if(!overflow_) { line_[received_]=0;command(line_,now); } received_=0;overflow_=false; }
        else if(c!='\r') { if(received_<sizeof(line_)-1)line_[received_++]=c;else overflow_=true; }
    }
    if(now-nextSample_>=20) { nextSample_=now;simulated_.inject(vector_[0],vector_[1],vector_[2],now); }
    InputFrame result=real_?physical_.input(now,up_,reading_):simulated_.input(now,3,2);
    // Without completed real calibration, report readings but do not issue business events.
    if(real_ && (!up_||!reading_))result=InputFrame{};
    if(event_.activity||event_.shake) { result.activity|=event_.activity;result.shake|=event_.shake;result.settled=false; }
    else result.settled|=event_.settled;
    result.closeSettings=event_.closeSettings;event_=InputFrame{};
    return result;
}
void LabController::publish(TimeMs now) {
    if(now-rateSince_>=1000) {
        const float seconds=(now-rateSince_)/1000.0f;
        sampleHz_=(physical_.samples-lastSamples_)/seconds;frameHz_=(oled_.frames()-lastFrames_)/seconds;
        lastSamples_=physical_.samples;lastFrames_=oled_.frames();rateSince_=now;
    }
    if(now-lastState_<200 || tx_.length()-sent_>3000)return;
    lastState_=now;
    StaticJsonDocument<4096> doc;
    const auto s=app_.snapshot(now);
    auto& motion=real_?physical_:simulated_;
    doc["type"]="state";doc["protocol"]="fliptick-lab-v1";doc["seq"]=++seq_;doc["ms"]=now;
    doc["mode"]=real_?"real":"sim";doc["state"]=stateName(s.state);doc["face"]=unsigned(s.stableFace);
    doc["candidate"]=unsigned(motion.candidate);doc["axis"]=motion.axis;
    doc["stable_ms"]=motion.fresh(now)&&motion.axis ? now-motion.stableSince:0;
    doc["remaining_ms"]=s.remainingMs;doc["duration_ms"]=s.durationMs;doc["ready_ms"]=s.readyRemainingMs;
    doc["rotation"]=unsigned(s.rotation);doc["display_on"]=s.displayOn;doc["armed"]=s.shakeArmed;doc["revision"]=s.revision;
    doc["sensor_ok"]=physical_.available;doc["sensor_fresh"]=physical_.fresh(now);doc["input_fresh"]=motion.fresh(now);
    doc["sample_hz"]=sampleHz_;doc["frame_hz"]=frameHz_;doc["i2c_errors"]=physical_.errors+oled_.errors();doc["tx_dropped"]=dropped_;
    doc["oled_ok"]=oled_.available();doc["oled_hz"]=oledHz_;doc["mirror_hz"]=mirrorHz_;
    doc["bound_up"]=real_?up_:3;doc["bound_reading"]=real_?reading_:2;doc["short_timers"]=build::kShortTimers;
    JsonArray g=doc.createNestedArray("g"),raw=doc.createNestedArray("raw");
    for(int i=0;i<3;++i) { g.add(motion.g[i]);raw.add(motion.raw[i]); }
    if(now-lastMirror_>=1000/mirrorHz_) {
        lastMirror_=now;
        String hex;hex.reserve(2048);const char* digits="0123456789abcdef";
        for(int i=0;i<1024;++i) { const auto b=oled_.pixels()[i];hex+=digits[b>>4];hex+=digits[b&15]; }
        doc["pixels"]=hex;doc["frame_seq"]=oled_.frames();doc["frame_rotation"]=oled_.frameRotation();doc["frame_on"]=oled_.visible();
    }
    enqueue(doc);flush();
}
}
#endif
