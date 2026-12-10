#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_LAB
#include <ArduinoJson.h>
#include "MotionInput.h"
#include "ClockTilt.h"
#include "../app/Application.h"
#include "../ui/OledUiBackend.h"
#include "../platform/CountdownSleep.h"
namespace fliptick {
class LabController {
public:
    LabController(Application& app,OledUiBackend& oled):app_(app),oled_(oled) {}
    void begin(TimeMs now);
    InputFrame poll(TimeMs now);
    void publish(TimeMs now);
    void maybeSleep(TimeMs now);
private:
    void command(const char* line,TimeMs now);
    bool enqueue(JsonDocument& doc, bool telemetry=false);
    void flush();
    void captureSample(TimeMs now);
    Application& app_; OledUiBackend& oled_;
    MotionInput physical_, simulated_;
    ClockTilt clockTilt_;
#if FLIPTICK_BUS_BENCH
    MotionInput replay_;
    DisplayRotation previewRotation_=DisplayRotation::Unchanged;
#endif
    bool real_=false;
    int up_=0,reading_=0;
    float vector_[3]={0,0,1};
    InputFrame event_;
    InputFrame lastInput_;
    TimeMs decisionAt_=0;
    bool capturing_=false;
    uint32_t captureToken_=0,captureSeq_=0,captureDropped_=0;
    uint32_t captureRevision_=UINT32_MAX;
    String captureQueue_[16];
    uint8_t captureHead_=0,captureCount_=0;
    StaticJsonDocument<2560> capturePacket_;
    StaticJsonDocument<6144> statePacket_;
    char line_[512]={}; size_t received_=0; bool overflow_=false;
    String tx_, acknowledgements_, pendingState_, pendingMotion_; size_t sent_=0;
    TimeMs nextSample_=0,lastState_=0,lastMotion_=0,lastMirror_=0,rateSince_=0;
    uint32_t lastSamples_=0,lastFrames_=0,seq_=0,dropped_=0;
    float sampleHz_=0,frameHz_=0;
    uint8_t oledHz_=15,mirrorHz_=2;
    unsigned tapThresholdMg_=250,activitySensitivity_=100;
    unsigned intThresholdMg_=768;
    bool parametersSaved_=false, motionSettled_=false;
    TimeMs lastTapAt_=0,lastShakeAt_=0;
    CountdownSleep sleep_;
    bool wakeGuard_=false,probeNextSleep_=false;
    bool sleepHardwareTest_=false;
    TimeMs wakeGuardStarted_=0;
    const char* sleepBlocked_="not_countdown";
};
}
#endif
