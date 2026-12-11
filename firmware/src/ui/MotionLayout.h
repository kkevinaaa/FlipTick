#pragma once
#include "../config/BuildConfig.h"
#if FLIPTICK_OLED
#include "UiBackend.h"
#include "ReboundMotion.h"
#include <U8g2lib.h>

namespace fliptick {
// Semantic glyphs move in physical OLED coordinates. Rolling is clipped in each
// glyph's local coordinates BEFORE that glyph is moved/rotated into the frame.
class MotionLayout {
public:
    static constexpr uint16_t kTurnMs = 760, kRollMs = 220;
    static constexpr unsigned kReadyFlashHoldMs = 50, kReadyFlashFadeMs = 300;
    static constexpr unsigned kReadyFlashMs = kReadyFlashHoldMs + kReadyFlashFadeMs;
    void reset() { initialized_=turning_=rolling_=pauseMoving_=clockReadyMoving_=false; readyExitUntil_=0; readyLabelHeight_=0; }
    bool render(U8G2& display,const UiModel& model,TimeMs now,bool animate);
    bool turning() const { return turning_; }
    bool rolling() const { return rolling_; }
    bool pauseMoving() const { return pauseMoving_; }
    bool clockReadyMoving() const { return clockReadyMoving_; }
    float readyLabelHeight() const { return readyLabelHeight_; }
    bool leavingReady(TimeMs now) const { return now < readyExitUntil_; }
    uint32_t readyExitElapsed(TimeMs now) const {
        return now < readyExitUntil_ ? kReadyExitMs - uint32_t(readyExitUntil_ - now) : kReadyExitMs;
    }
    float pauseIconPosition() const { return pauseIcon_; }
    float pauseTextPosition() const { return pauseDigits_.position; }
    uint32_t turns() const { return turns_; }
    float arcLength() const { return arcEnd_-arcStart_; }
    float turnFraction() const { return fraction_; }
    void setCooperate(void (*callback)(void*),void* context) { cooperate_=callback;context_=context; }
private:
    static constexpr int kDigits=7,kNodes=19;
    static constexpr unsigned kReadyLabelMs = 320;
    static constexpr uint32_t kReadyExitMs = kReadyLabelMs > kReadyFlashMs ? kReadyLabelMs : kReadyFlashMs;
    struct Pose {
        float x,y,angle,alpha;
        Pose(float px=0,float py=0,float a=0,float opacity=0):x(px),y(py),angle(a),alpha(opacity) {}
    };
    struct Digit {
        uint8_t source[128]={},target[128]={};
        char value=0; uint8_t width=0,height=0;
        TimeMs started=0; bool moving=false;
        bool strip=false;uint8_t steps=1,base=0;int8_t direction=1;uint16_t duration=kRollMs;
    } digits_[2*kDigits];
    void updatePause(Page page, bool fresh, bool portrait, TimeMs now);
    rebound::Sample pauseDigits_, pauseDigitsFrom_;
    TimeMs pauseMotionAt_ = 0;
    TimeMs readyExitUntil_ = 0;
    static constexpr unsigned kClockReadyMs = 680;
    unsigned clockReadyAge_ = 0; // Cursor runs forward on selection and backward on return.
    TimeMs clockReadyFrameAt_ = 0;
    bool clockReadyMoving_ = false;
    bool lastColonLit_ = false, clockReadySourceColonLit_ = false, clockReadyTargetColonLit_ = false;
    float readyLabelHeight_ = 0; // Remaining fraction of the baseline's distance to the top.
    bool pauseMoving_ = false, pausePortrait_ = false;
    float pauseIcon_ = 0, pauseIconFrom_ = 0;
    Pose from_[kNodes],to_[kNodes],current_[kNodes];
    uint8_t composed_[1024]={};
    bool initialized_=false,turning_=false,rolling_=false;
    uint8_t rotation_=0,family_=0; Page page_=Page::Clock;
    TimeMs turnStarted_=0;
    uint16_t turnDuration_=kTurnMs;
    uint8_t firstLength_=0,secondLength_=0;
    uint32_t turns_=0;
    int64_t previousValue_=0;
    bool previousValid_=false;
    uint8_t digitAtlas_[10][128]={};const uint8_t* atlasFont_=nullptr;
    float fraction_=1,arcFromStart_=0,arcFromEnd_=0,arcTargetStart_=0,arcStart_=0,arcEnd_=0;
    void (*cooperate_)(void*)=nullptr;void* context_=nullptr;
    void glyph(U8G2&,const char*,const uint8_t*,uint8_t*,int&,int&);
    void digitImage(const Digit&,TimeMs,int,uint8_t*) const;
    void blit(const uint8_t*,int,int,const Pose&,int scrollRows=0,int firstRow=0);
    void ring(float,float);
};
}
#endif
