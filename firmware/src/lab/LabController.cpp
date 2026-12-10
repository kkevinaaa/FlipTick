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
const char* changeName(Change c) {
    switch(c) {
    case Change::Boot:return "Boot"; case Change::SelectDuration:return "SelectDuration";
    case Change::Start:return "Start";case Change::Pause:return "Pause";case Change::Resume:return "Resume";
    case Change::Cancel:return "Cancel";case Change::Complete:return "Complete";
    case Change::PauseExpired:return "PauseExpired";case Change::AlarmFinished:return "AlarmFinished";
    case Change::OpenSettings:return "OpenSettings";case Change::CloseSettings:return "CloseSettings";
    case Change::CancelFinished:return "CancelFinished";
    }return "Unknown";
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
        else if(captureCount_) {
            tx_=captureQueue_[captureHead_];captureQueue_[captureHead_]="";
            captureHead_=(captureHead_+1)%16;--captureCount_;
        }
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
#if FLIPTICK_BUS_BENCH
    StaticJsonDocument<1024> ack;
#else
    StaticJsonDocument<384> ack;
#endif
    ack["type"]="ack"; ack["protocol"]="fliptick-lab-v1";
    const auto error=deserializeJson(request,line);
    ack["id"]=request["id"] | 0;
    const char* problem=nullptr;
    const char* cmd=request["cmd"] | "";
    if(error) problem="invalid_json";
    else if(!strcmp(cmd,"hello")) { ack["capture_schema"]=1; }
    else if(!strcmp(cmd,"capture")) {
        if(!request["enabled"].is<bool>())problem="invalid_capture";
        else {
            const bool enabled=request["enabled"].as<bool>();
            if(enabled) {
                ++captureToken_;captureDropped_=0;captureRevision_=UINT32_MAX;
                captureSeq_=(real_?physical_:simulated_).samples;
                for(auto& packet:captureQueue_)packet="";
                captureHead_=captureCount_=0;
            }
            capturing_=enabled;
            ack["ms"]=now;
            ack["capture_token"]=captureToken_;ack["last_sample_seq"]=captureSeq_;
            ack["capture_dropped"]=captureDropped_;
        }
    }
#if FLIPTICK_BUS_BENCH
    else if(!strcmp(cmd,"replay")) {
        if(request["reset"] | false)replay_.reset();
        auto samples=request["samples"].as<JsonArray>();
        if(samples.size()>8)problem="too_many_samples";
        else {
            auto events=ack.createNestedArray("events");
            auto taps=ack.createNestedArray("tap_events");
            for(JsonArray a:samples) {
                if(a.size()!=4) {problem="invalid_sample";break;}
                const auto frame=replay_.replayRaw(a[0].as<uint32_t>(),a[1].as<int>(),a[2].as<int>(),a[3].as<int>());
                if(frame.shake)events.add(a[0]);
                if(frame.tap) {auto tap=taps.createNestedArray();tap.add(a[0]);tap.add(frame.tapStartedAt);}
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
        else { lastTapAt_=lastShakeAt_=0;real_=!strcmp(mode,"real");app_.resetSession(now);physical_.reset();simulated_.reset();clockTilt_.reset();event_=InputFrame{}; vector_[0]=vector_[1]=0;vector_[2]=1; }
    } else if(!strcmp(cmd,"reset")) { app_.resetSession(now);physical_.reset();simulated_.reset();clockTilt_.reset(); }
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
            else { up_=nextUp;reading_=nextRead;app_.resetSession(now);physical_.reset();clockTilt_.reset(); }
        }
    } else if(!strcmp(cmd,"sound")) {
        const unsigned volume=request["volume"] | 0U;
        if(!request["volume"].is<unsigned>() || volume<1 || volume>100)problem="invalid_sound_volume";
        else {
            const auto result=app_.setSoundVolume(uint8_t(volume),now);
            if(result==SaveResult::StorageFailed)problem="storage_failed";
            else if(result==SaveResult::Invalid)problem="invalid_sound_volume";
            else { ack["saved"]=true;ack["volume"]=app_.settings().soundVolume; }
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
    const auto current=app_.snapshot(now);
    InputFrame result=real_?physical_.input(now,up_,reading_):simulated_.input(now,3,2);
    // Without completed real calibration, report readings but do not issue business events.
    if(real_ && (!up_||!reading_))result=InputFrame{};
    if(event_.activity||event_.shake) { result.activity|=event_.activity;result.tap|=event_.tap;result.shake|=event_.shake;result.settled=false; }
    else result.settled|=event_.settled;
    result.closeSettings=event_.closeSettings;event_=InputFrame{};
    auto& motion=real_?physical_:simulated_;
    float magnitude=0;
    for(int i=0;i<3;++i)magnitude+=motion.calibrated[i]*motion.calibrated[i];
    const bool timerFace=result.stableFace>=FaceId::Face1 && result.stableFace<=FaceId::Face4;
    const bool tiltEnabled=current.state==AppState::Clock && current.stableFace==FaceId::ScreenUp &&
        !result.inputUnavailable && !result.shake && !result.tap && !timerFace &&
        result.stableFace!=FaceId::ScreenDown && magnitude>.65f*.65f && magnitude<1.35f*1.35f;
    // Dwell advances with sensor samples, not repeated loop reads of one value.
    const auto rotation=clockTilt_.update(motion.lastSample,tiltEnabled,motion.filtered,real_?up_:3,real_?reading_:2);
    // Face classification and side-face rotations keep priority. A clock tilt
    // only supplies a display direction; it never fabricates ScreenUp/Ready.
    if(result.rotation==DisplayRotation::Unchanged && rotation!=DisplayRotation::Unchanged)
        result.rotation=rotation;
    if(result.tap)lastTapAt_=now;
    if(result.shake)lastShakeAt_=now;
    motionSettled_=result.settled;
    lastInput_=result;decisionAt_=now;
    return result;
}
void LabController::captureSample(TimeMs now) {
    auto& motion=real_?physical_:simulated_;
    if(!capturing_ || !motion.fresh(now) || motion.samples==captureSeq_)return;
    captureSeq_=motion.samples;
    if(captureCount_==16) { ++captureDropped_;return; }
    auto& packet=capturePacket_;packet.clear();
    const auto state=app_.snapshot(decisionAt_);
    packet["type"]="sample";packet["protocol"]="fliptick-lab-v1";
    packet["capture_token"]=captureToken_;packet["capture_dropped"]=captureDropped_;
    packet["sample_ms"]=motion.lastSample;packet["sample_seq"]=motion.samples;
    packet["decision_ms"]=decisionAt_;packet["observed_ms"]=now;
    packet["mode"]=real_?"real":"sim";packet["state"]=stateName(state.state);
    packet["revision"]=state.revision;packet["change"]=changeName(state.change);
    packet["face"]=unsigned(state.stableFace);packet["candidate"]=unsigned(motion.candidate);
    packet["input_face"]=unsigned(lastInput_.stableFace);
    packet["axis"]=motion.axis;packet["rotation"]=unsigned(state.rotation);
    packet["remaining_ms"]=state.remainingMs;packet["display_on"]=state.displayOn;
    packet["armed"]=state.shakeArmed;packet["input_fresh"]=motion.fresh(now);
    packet["repeat_available"]=state.repeatAvailable;packet["repeat_face"]=unsigned(state.repeatFace);
    packet["repeat_duration_ms"]=state.repeatDurationMs;
    packet["alarm_enabled"]=state.alarmEnabled;packet["sound_notice"]=state.soundNoticeActive;
    packet["buzzer_on"]=app_.buzzerOn();packet["buzzer_duty"]=app_.buzzerDuty();
    packet["activity"]=lastInput_.activity;packet["tap"]=lastInput_.tap;packet["shake"]=lastInput_.shake;
    packet["tap_started_ms"]=lastInput_.tapStartedAt;
    packet["tap_vector_g"]=motion.tapVector();packet["tap_detector_phase"]=motion.tapPhase();
    packet["shake_fraction"]=motion.shakeFraction();packet["shake_reversals"]=motion.shakeReversals();
    packet["clock_tilt_deg"]=clockTilt_.angle();packet["clock_tilt_candidate"]=clockTilt_.candidate();
    packet["clock_tilt_armed"]=clockTilt_.armed();
    packet["settled"]=lastInput_.settled;packet["pose_unstable"]=lastInput_.poseUnstable;
    packet["stable_ms"]=motion.axis?decisionAt_-motion.stableSince:0;
    packet["sensor_errors"]=physical_.errors;packet["oled_errors"]=oled_.errors();
    auto raw=packet.createNestedArray("raw"),g=packet.createNestedArray("g");
    auto cal=packet.createNestedArray("calibrated_g"),filtered=packet.createNestedArray("filtered_g");
    for(int i=0;i<3;++i) { raw.add(motion.raw[i]);g.add(motion.g[i]);cal.add(motion.calibrated[i]);filtered.add(motion.filtered[i]); }
    String& pending=captureQueue_[(captureHead_+captureCount_)%16];
    serializeJson(packet,pending);pending+='\n';++captureCount_;
}
void LabController::publish(TimeMs now) {
    if(capturing_) {
        const auto s=app_.snapshot(decisionAt_);
        if(s.revision!=captureRevision_ || lastInput_.tap || lastInput_.shake) {
            StaticJsonDocument<512> event;
            event["type"]=s.revision!=captureRevision_?"transition":"gesture";
            event["protocol"]="fliptick-lab-v1";event["capture_token"]=captureToken_;
            event["decision_ms"]=decisionAt_;event["sample_ms"]=(real_?physical_:simulated_).lastSample;
            event["state"]=stateName(s.state);event["change"]=changeName(s.change);event["revision"]=s.revision;
            event["tap"]=lastInput_.tap;event["shake"]=lastInput_.shake;
            event["tap_started_ms"]=lastInput_.tapStartedAt;
            event["input_face"]=unsigned(lastInput_.stableFace);event["face"]=unsigned(s.stableFace);
            event["alarm_enabled"]=s.alarmEnabled;
            enqueue(event);captureRevision_=s.revision;
        }
    }
    captureSample(now);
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
    auto& doc=statePacket_;doc.clear();
    const auto s=app_.snapshot(now);
    auto& motion=real_?physical_:simulated_;
    doc["type"]="state";doc["protocol"]="fliptick-lab-v1";doc["seq"]=++seq_;doc["ms"]=now;
    doc["mode"]=real_?"real":"sim";doc["state"]=stateName(s.state);doc["face"]=unsigned(s.stableFace);
    doc["change"]=changeName(s.change);doc["capture_schema"]=1;
    doc["repeat_available"]=s.repeatAvailable;doc["repeat_face"]=unsigned(s.repeatFace);
    doc["repeat_duration_ms"]=s.repeatDurationMs;
    doc["capture_active"]=capturing_;doc["capture_dropped"]=captureDropped_;
    doc["candidate"]=unsigned(motion.candidate);doc["axis"]=motion.axis;
    doc["stable_ms"]=motion.fresh(now)&&motion.axis ? now-motion.stableSince:0;
    doc["cancel_elapsed_ms"]=s.state==AppState::Cancelled ? now-s.cancelStartedMs : 0;
    doc["cancel_from_pause"]=s.cancelledFromPause;
    doc["remaining_ms"]=s.remainingMs;doc["duration_ms"]=s.durationMs;doc["ready_ms"]=s.readyRemainingMs;
    doc["rotation"]=unsigned(s.rotation);doc["display_on"]=s.displayOn;doc["armed"]=s.shakeArmed;doc["revision"]=s.revision;
    doc["clock_tilt_deg"]=clockTilt_.angle();doc["clock_tilt_candidate"]=clockTilt_.candidate();
    doc["clock_tilt_armed"]=clockTilt_.armed();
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
    doc["alarm_enabled"]=s.alarmEnabled;doc["sound_volume"]=app_.settings().soundVolume;
    doc["sound_notice"]=s.soundNoticeActive;doc["sound_storage_error"]=app_.soundStorageError();
    doc["alarm_elapsed_ms"]=s.alarmElapsedMs;doc["alarm_sound_active"]=s.alarmSoundActive;
    doc["buzzer_ok"]=app_.buzzerAvailable();doc["buzzer_on"]=app_.buzzerOn();
    doc["buzzer_duty"]=app_.buzzerDuty();doc["buzzer_pulses"]=app_.buzzerPulses();
    doc["bound_up"]=real_?up_:3;doc["bound_reading"]=real_?reading_:2;doc["short_timers"]=build::kShortTimers;
    doc["calibration_source"]=real_?motionCalibration::kSource:"simulation_calibrated";
    auto bias=doc.createNestedArray("calibration_bias"),scale=doc.createNestedArray("calibration_scale");
    for(int i=0;i<3;++i) { bias.add(real_?motionCalibration::kBias[i]:0.f);scale.add(real_?motionCalibration::kScale[i]:1.f); }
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
