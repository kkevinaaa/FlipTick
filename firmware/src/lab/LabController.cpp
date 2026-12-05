#include "LabController.h"
#if FLIPTICK_LAB
#include <Arduino.h>
#include <Preferences.h>
#include <math.h>
#include <Wire.h>
#include "../config/MotionCalibration.h"
namespace fliptick {
namespace {
const char* stateName(AppState s) {
    switch(s) {
    case AppState::Ready:return "Ready"; case AppState::Countdown:return "Countdown";
    case AppState::Paused:return "Paused"; case AppState::Alarm:return "Alarm";
    case AppState::Cancelled:return "Cancelled";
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
        uint32_t values[6]={0,0,0,0,0,100};
        const size_t length=prefs.getBytesLength("parameters");
        if((length==20 || length==24) &&
           prefs.getBytes("parameters",values,length)==length &&
           ((length==20 && values[0]==1)||(length==24 && values[0]==2)) && values[1]>=1 && values[1]<=20 && values[2]>=1 && values[2]<=5 &&
           values[3]>=5 && values[3]<=60 && values[4]>=100 && values[4]<=600 && values[5]>=50 && values[5]<=150) {
            oledHz_=values[1];mirrorHz_=values[2];app_.setScreenOffSeconds(values[3],now);
            tapThresholdMg_=values[4];activitySensitivity_=values[5];parametersSaved_=values[0]==2;
        }
        prefs.end();
    }
    physical_.setTapThresholdMg(tapThresholdMg_);simulated_.setTapThresholdMg(tapThresholdMg_);
    physical_.setActivitySensitivity(activitySensitivity_);simulated_.setActivitySensitivity(activitySensitivity_);
    if(up_<-3 || up_>3 || reading_<-3 || reading_>3 || (!up_ && reading_) || (up_ && abs(up_)==abs(reading_))) up_=reading_=0;
    rateSince_=now; oled_.setRefreshHz(oledHz_);
}
bool LabController::enqueue(JsonDocument& doc, bool telemetry) {
    // Keep the in-flight JSON line intact, but never queue a history of images.
    if(telemetry) {
        if(pendingState_.length())++dropped_;
        pendingState_="";serializeJson(doc,pendingState_);pendingState_+='\n';
    } else {
        if(acknowledgements_.length()+measureJson(doc)+1>8192) { ++dropped_;return false; }
        serializeJson(doc,acknowledgements_);acknowledgements_+='\n';
    }
    return true;
}
void LabController::flush() {
    if(!Serial) { tx_="";acknowledgements_="";pendingState_="";pendingMotion_="";sent_=0;return; }
    if(sent_>=tx_.length()) {
        // Commands take priority over the next telemetry packet.
        if(acknowledgements_.length()) { tx_=acknowledgements_;acknowledgements_=""; }
        else if(pendingState_.length()) { tx_=pendingState_;pendingState_=""; }
        else { tx_=pendingMotion_;pendingMotion_=""; }
        sent_=0;
    }
    if(!tx_.length())return;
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
#if FLIPTICK_BUS_BENCH
    else if(!strcmp(cmd,"replay")) {
        if(request["reset"] | false)replay_.reset();
        auto samples=request["samples"].as<JsonArray>();
        if(samples.size()>8)problem="too_many_samples";
        else {
            auto events=ack.createNestedArray("events");
            for(JsonArray a:samples) {
                if(a.size()!=4) {problem="invalid_sample";break;}
                if(replay_.replayRaw(a[0].as<uint32_t>(),a[1].as<int>(),a[2].as<int>(),a[3].as<int>()))events.add(a[0]);
            }
        }
    }
    else if(!strcmp(cmd,"bench")) {
        const unsigned hz=request["bus_hz"] | 0U;
        if(hz!=100000 && hz!=400000)problem="invalid_bus_hz";
        else if(!Wire.setClock(hz))problem="bus_clock_failed";
        else { oled_.setPartialUpdates(request["partial"] | false);ack["bus_hz"]=Wire.getClock(); }
    }
#endif
    else if(!strcmp(cmd,"mode")) {
        const char* mode=request["value"] | "";
        if(strcmp(mode,"real") && strcmp(mode,"sim")) problem="invalid_mode";
        else { lastTapAt_=lastShakeAt_=0;real_=!strcmp(mode,"real");app_.resetSession(now);physical_.reset();simulated_.reset();event_=InputFrame{}; vector_[0]=vector_[1]=0;vector_[2]=1; }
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
            if(!strcmp(action,"tap"))event_.activity=event_.tap=true;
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
        const bool hasActivity=request.containsKey("activity_sensitivity");
        const unsigned activity=request["activity_sensitivity"] | 0U;
        const bool hasTap=request.containsKey("tap_threshold_mg");
        const unsigned tapMg=request["tap_threshold_mg"] | 0U;
        const bool hasTimeout=request.containsKey("screen_off_seconds");
        const uint32_t seconds=request["screen_off_seconds"] | 0U;
        if(a<1||a>20||b<1||b>5)problem="invalid_rates";
        else if(hasActivity && (!request["activity_sensitivity"].is<unsigned>() || activity<50 || activity>150))problem="invalid_activity_sensitivity";
        else if(hasTap && (!request["tap_threshold_mg"].is<unsigned>() || tapMg<100 || tapMg>600))problem="invalid_tap_threshold";
        else if(hasTimeout && (!request["screen_off_seconds"].is<uint32_t>() || seconds<5 || seconds>60))
            problem="invalid_screen_off_seconds";
        else {
            const uint32_t nextSeconds=hasTimeout?seconds:app_.screenOffSeconds();
            const uint32_t nextActivity=hasActivity?activity:activitySensitivity_;
            const uint32_t nextTap=hasTap?tapMg:tapThresholdMg_;
            const bool changed=!parametersSaved_ || a!=oledHz_ || b!=mirrorHz_ ||
                nextSeconds!=app_.screenOffSeconds() || nextTap!=tapThresholdMg_ || nextActivity!=activitySensitivity_;
            bool saved=true;
            if(changed) {
                // One versioned blob commits the entire parameter set together.
                const uint32_t values[6]={2,uint32_t(a),uint32_t(b),nextSeconds,nextTap,nextActivity};
                Preferences prefs;
                saved=prefs.begin("fliptick-lab",false);
                if(saved) { saved=prefs.putBytes("parameters",values,sizeof(values))==sizeof(values);prefs.end(); }
            }
            if(!saved)problem="storage_failed";
            else {
                parametersSaved_=true;
                activitySensitivity_=nextActivity;physical_.setActivitySensitivity(nextActivity);simulated_.setActivitySensitivity(nextActivity);
                if(nextTap!=tapThresholdMg_) { physical_.setTapThresholdMg(nextTap);simulated_.setTapThresholdMg(nextTap); }
                tapThresholdMg_=nextTap;oledHz_=a;mirrorHz_=b;oled_.setRefreshHz(a);
                if(hasTimeout)app_.setScreenOffSeconds(nextSeconds,now);
                ack["saved"]=true;
            }
        }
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
    if(event_.activity||event_.shake) { result.activity|=event_.activity;result.tap|=event_.tap;result.shake|=event_.shake;result.settled=false; }
    else result.settled|=event_.settled;
    result.closeSettings=event_.closeSettings;event_=InputFrame{};
    if(result.tap)lastTapAt_=now;
    if(result.shake)lastShakeAt_=now;
    motionSettled_=result.settled;
    return result;
}
void LabController::publish(TimeMs now) {
    if(now-rateSince_>=1000) {
        const float seconds=(now-rateSince_)/1000.0f;
        sampleHz_=(physical_.samples-lastSamples_)/seconds;frameHz_=(oled_.frames()-lastFrames_)/seconds;
        lastSamples_=physical_.samples;lastFrames_=oled_.frames();rateSince_=now;
    }
    if(now-lastMotion_>=40) {
        lastMotion_=now;
        auto& motion=real_?physical_:simulated_;
#if FLIPTICK_BUS_BENCH
        StaticJsonDocument<1536> packet;
#else
        StaticJsonDocument<768> packet;
#endif
        packet["type"]="motion";packet["protocol"]="fliptick-lab-v1";
        packet["ms"]=now;packet["sample_ms"]=motion.lastSample;packet["mode"]=real_?"real":"sim";
        packet["face"]=unsigned(app_.snapshot(now).stableFace);
        packet["stable_ms"]=motion.fresh(now)&&motion.axis?now-motion.stableSince:0;
        packet["tap_ms"]=lastTapAt_;packet["shake_ms"]=lastShakeAt_;packet["settled"]=motionSettled_;
        packet["input_fresh"]=motion.fresh(now);packet["sample_seq"]=motion.samples;
        auto g=packet.createNestedArray("g"),raw=packet.createNestedArray("raw"),cal=packet.createNestedArray("calibrated_g");
        for(int i=0;i<3;++i){g.add(motion.g[i]);raw.add(motion.raw[i]);cal.add(motion.calibrated[i]);}
#if FLIPTICK_BUS_BENCH
        auto times=packet.createNestedArray("sample_times");
        for(uint8_t i=0;i<physical_.traceCount;++i)
            times.add(physical_.trace[(physical_.traceNext+32-physical_.traceCount+i)%32]);
        packet["physical_seq"]=physical_.samples;
#endif
        if(pendingMotion_.length())++dropped_;
        pendingMotion_="";serializeJson(packet,pendingMotion_);pendingMotion_+='\n';
        flush();
    }
    if(now-lastState_<200)return;
    lastState_=now;
    StaticJsonDocument<4096> doc;
    const auto s=app_.snapshot(now);
    auto& motion=real_?physical_:simulated_;
    doc["type"]="state";doc["protocol"]="fliptick-lab-v1";doc["seq"]=++seq_;doc["ms"]=now;
    doc["mode"]=real_?"real":"sim";doc["state"]=stateName(s.state);doc["face"]=unsigned(s.stableFace);
    doc["candidate"]=unsigned(motion.candidate);doc["axis"]=motion.axis;
    doc["stable_ms"]=motion.fresh(now)&&motion.axis ? now-motion.stableSince:0;
    doc["cancel_elapsed_ms"]=s.state==AppState::Cancelled ? now-s.cancelStartedMs : 0;
    doc["cancel_from_pause"]=s.cancelledFromPause;
    doc["remaining_ms"]=s.remainingMs;doc["duration_ms"]=s.durationMs;doc["ready_ms"]=s.readyRemainingMs;
    doc["rotation"]=unsigned(s.rotation);doc["display_on"]=s.displayOn;doc["armed"]=s.shakeArmed;doc["revision"]=s.revision;
    doc["sensor_ok"]=physical_.available;doc["sensor_fresh"]=physical_.fresh(now);doc["input_fresh"]=motion.fresh(now);
    doc["sample_hz"]=sampleHz_;doc["frame_hz"]=frameHz_;doc["i2c_errors"]=physical_.errors+oled_.errors();doc["tx_dropped"]=dropped_;
    doc["oled_ok"]=oled_.available();doc["oled_hz"]=oledHz_;doc["mirror_hz"]=mirrorHz_;
    doc["oled_write_ms"]=oled_.writeMs();
    doc["bus_hz"]=Wire.getClock();doc["oled_payload_bytes"]=oled_.payloadBytes();
#if FLIPTICK_BUS_BENCH
    doc["oled_frames_total"]=oled_.frames();doc["oled_write_total_ms"]=oled_.writeTotalMs();
    doc["oled_payload_total_bytes"]=oled_.payloadTotalBytes();
#endif
    doc["oled_frame_valid"]=oled_.frameValid();
    doc["oled_errors"]=oled_.errors();doc["sensor_errors"]=physical_.errors;
    doc["tx_pending_bytes"]=tx_.length()-sent_+acknowledgements_.length()+pendingState_.length()+pendingMotion_.length();
    doc["activity_sensitivity"]=activitySensitivity_;
    doc["parameters_saved"]=parametersSaved_;
    doc["tap_threshold_mg"]=tapThresholdMg_;
    doc["screen_off_seconds"]=app_.screenOffSeconds();doc["completion_seconds"]=app_.completionSeconds();
    doc["bound_up"]=real_?up_:3;doc["bound_reading"]=real_?reading_:2;doc["short_timers"]=build::kShortTimers;
    doc["calibration_source"]=real_?motionCalibration::kSource:"simulation_calibrated";
    JsonArray corrected=doc.createNestedArray("calibrated_g");
    for(int i=0;i<3;++i)corrected.add(motion.calibrated[i]);
    JsonArray g=doc.createNestedArray("g"),raw=doc.createNestedArray("raw");
    for(int i=0;i<3;++i) { g.add(motion.g[i]);raw.add(motion.raw[i]); }
    if(now-lastMirror_>=1000/mirrorHz_) {
        lastMirror_=now;
        String hex;hex.reserve(2048);const char* digits="0123456789abcdef";
        for(int i=0;i<1024;++i) { const auto b=oled_.pixels()[i];hex+=digits[b>>4];hex+=digits[b&15]; }
        doc["pixels"]=hex;doc["frame_seq"]=oled_.frames();doc["frame_rotation"]=oled_.frameRotation();doc["frame_on"]=oled_.visible();
    }
    enqueue(doc,true);flush();
}
}
#endif
