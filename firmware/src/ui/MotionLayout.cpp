#include "MotionLayout.h"
#include "ColonPixels.h"
#include "Easing.h"
#if FLIPTICK_OLED
#include <math.h>
#include <string.h>
#include <stdio.h>
#include <time.h>

namespace fliptick {
namespace {
constexpr float pi=3.14159265359f;
constexpr float horizontal=111,vertical=47,radius=6,quarter=pi*radius/2;
constexpr float perimeter=2*horizontal+2*vertical+4*quarter;
float clamp(float v,float lo,float hi) {return fminf(hi,fmaxf(lo,v));}
float mix(float a,float b,float t) {return a+(b-a)*t;}
float back(float t) {const float u=t-1,s=.75f;return 1+(s+1)*u*u*u+s*u*u;}
bool readPixel(const uint8_t* b,int x,int y,int w) {const int n=y*w+x;return (b[n/8]>>(n%8))&1;}
void set(uint8_t* b,int x,int y,int w) {const int n=y*w+x;b[n/8]|=1<<(n%8);}
void physical(float& x,float& y,unsigned rotation) {
    const float a=x,b=y;
    switch(rotation) {
    case 1:x=127-b;y=a;break;
    case 2:x=127-a;y=63-b;break;
    case 3:x=b;y=63-a;break;
    }
}
}
void MotionLayout::glyph(U8G2& d,const char* text,const uint8_t* font,uint8_t* out,int& w,int& h) {
    d.clearBuffer();d.setFont(font);
    w=d.getStrWidth(text)+2;h=d.getAscent()-d.getDescent()+1;
    w=min(w,128);h=min(h,64);
    d.drawStr(0,d.getAscent(),text);
    memset(out,0,(w*h+7)/8);
    const auto* b=d.getBufferPtr();
    for(int y=0;y<h;++y)for(int x=0;x<w;++x)
        if(b[(y/8)*128+x]&(1<<(y%8)))set(out,x,y,w);
}
void MotionLayout::digitImage(const Digit& d,TimeMs now,int direction,uint8_t* out) const {
    memset(out,0,128);
    float t=d.moving?clamp(now>=d.started?float(now-d.started)/d.duration:0,0,1):1;
    direction=d.direction;
    const float rebound=easing::kDigitReboundPx*easing::landingPulse(t);
    if(d.strip&&d.moving) {
        const float position=easing::easeInOutQuart(t)*d.steps+rebound/d.height;
        const int row=min(int(floorf(position)),int(d.steps)),shift=lroundf((position-row)*d.height);
        auto image=[&](int index)->const uint8_t* {
            if(index==0)return d.source;
            if(index>=d.steps)return d.target;
            const int digit=(int(d.base)+(direction<0?index:-index)+100)%10;
            return digitAtlas_[digit];
        };
        for(int y=0;y<d.height;++y)for(int x=0;x<d.width;++x) {
            const int oldY=y-direction*shift,newY=y+direction*(d.height-shift);
            if((oldY>=0&&oldY<d.height&&readPixel(image(row),x,oldY,d.width))||
               (row<d.steps&&newY>=0&&newY<d.height&&readPixel(image(row+1),x,newY,d.width)))set(out,x,y,d.width);
        }
        return;
    }
    // Ease-out settles a roll quickly; its local clipping window never rotates
    // independently from the digit's outer pose.
    const int shift=lroundf(easing::easeOutQuart(t)*d.height+rebound);
    for(int y=0;y<d.height;++y)for(int x=0;x<d.width;++x) {
        const int oldY=y-direction*shift,newY=y+direction*(d.height-shift);
        if((oldY>=0&&oldY<d.height&&readPixel(d.source,x,oldY,d.width)) ||
           (newY>=0&&newY<d.height&&readPixel(d.target,x,newY,d.width)))set(out,x,y,d.width);
    }
}
void MotionLayout::blit(const uint8_t* image,int w,int h,const Pose& p,int scrollRows,int firstRow) {
    if(p.alpha<=0)return;
    const float c=cosf(p.angle),s=sinf(p.angle),cx=(w-1)*.5f,cy=(h-1)*.5f;
    const float ex=fabsf(c)*w*.5f+fabsf(s)*h*.5f+1,ey=fabsf(s)*w*.5f+fabsf(c)*h*.5f+1;
    // ESP32-C3 has no floating-point unit. Inverse rasterization uses fixed
    // point increments; floating-point trig/rounding stays outside pixel loops.
    const int32_t cq=lroundf(c*16384),sq=lroundf(s*16384);
    const int32_t ox=lroundf((cx-c*p.x-s*p.y)*16384),oy=lroundf((cy+s*p.x-c*p.y)*16384);
    const int x0=max(0,int(floorf(p.x-ex))),x1=min(127,int(ceilf(p.x+ex)));
    for(int y=max(0,int(floorf(p.y-ey)));y<=min(63,int(ceilf(p.y+ey)));++y)
    {
        int32_t xq=cq*x0+sq*y+ox,yq=-sq*x0+cq*y+oy;
        for(int x=x0;x<=x1;++x,xq+=cq,yq-=sq) {
            const int sx=(xq+8192)>>14,sy=(yq+8192)>>14;
            const int sourceY=sy+scrollRows;
            if(sx>=0&&sy>=firstRow&&sx<w&&sy<h&&sourceY>=0&&sourceY<h&&readPixel(image,sx,sourceY,w) &&
                (p.alpha>=1 || (x*3+y*5)%16 < p.alpha*16))composed_[(y/8)*128+x]|=1<<(y%8);
        }
    }
}
void MotionLayout::ring(float start,float end) {
    const float length=clamp(end-start,0,perimeter);
    if(length<=0)return;
    for(int pixel=0;pixel<=int(ceilf(length));++pixel) {
        float d=fmodf(start+fminf(pixel,length)+horizontal/2,perimeter);
        if(d<0)d+=perimeter;
        float x,y;
        if(d<horizontal){x=8+d;y=2;}
        else if((d-=horizontal)<quarter){const float a=d/radius;x=119+radius*sinf(a);y=8-radius*cosf(a);}
        else if((d-=quarter)<vertical){x=125;y=8+d;}
        else if((d-=vertical)<quarter){const float a=d/radius;x=119+radius*cosf(a);y=55+radius*sinf(a);}
        else if((d-=quarter)<horizontal){x=119-d;y=61;}
        else if((d-=horizontal)<quarter){const float a=d/radius;x=8-radius*sinf(a);y=55+radius*cosf(a);}
        else if((d-=quarter)<vertical){x=2;y=55-d;}
        else {d-=vertical;const float a=d/radius;x=8-radius*cosf(a);y=8-radius*sinf(a);}
        const int ix=lroundf(x),iy=lroundf(y);
        // Same 5px U8g2 round line footprint (radius 2).
        for(int dy=-2;dy<=2;++dy)for(int dx=-2;dx<=2;++dx)
            if(dx*dx+dy*dy<=5 && ix+dx>=0&&ix+dx<128&&iy+dy>=0&&iy+dy<64)
                composed_[((iy+dy)/8)*128+ix+dx]|=1<<((iy+dy)%8);
    }
}
void MotionLayout::updatePause(Page page, bool fresh, bool portrait, TimeMs now) {
    const bool paused = page == Page::Paused;
    const float target = paused ? 1 : 0;
    if (fresh || (page != Page::Countdown && !paused)) {
        pauseMoving_ = false;
        pauseDigits_ = {target};
        pauseIcon_ = target;
        return;
    }
    auto digitsAt = [&](float goal, TimeMs age) {
        const float digitTravel = pausePortrait_ ? 14 : 8;
        const float scale = clamp(goal-pauseDigitsFrom_.position, -1, 1) / digitTravel;
        return rebound::sample(pauseDigitsFrom_, goal, scale*rebound::firstPixels(pausePortrait_),
                               scale*rebound::secondPixels(pausePortrait_), rebound::kDigitRiseMs, pausePortrait_, age);
    };
    if ((paused && page_ == Page::Countdown) || (page == Page::Countdown && page_ == Page::Paused)) {
        if (pauseMoving_) pauseDigits_ = digitsAt(page_ == Page::Paused ? 1 : 0, now-pauseMotionAt_);
        pauseDigitsFrom_ = pauseDigits_;
        pausePortrait_ = portrait;
        pauseMotionAt_ = now;
        pauseMoving_ = true;
        pauseIconFrom_ = pauseIcon_;
    }
    if (!pauseMoving_) return;
    const TimeMs elapsed = now - pauseMotionAt_;
    constexpr unsigned exitMs = 400;
    pauseDigits_ = digitsAt(target, elapsed);
    unsigned iconMs = exitMs;
    if (paused) {
        const float travel = pausePortrait_ ? 28 : 19; // Logical bottom edge to the top of the bars.
        const float scale = (1-pauseIconFrom_) / travel;
        pauseIcon_ = rebound::sample({pauseIconFrom_}, 1, scale*rebound::firstPixels(pausePortrait_),
                                     scale*rebound::secondPixels(pausePortrait_), rebound::kEntryRiseMs,
                                     pausePortrait_, elapsed).position;
        iconMs = rebound::duration(rebound::kEntryRiseMs, pausePortrait_);
    } else {
        pauseIcon_ = mix(pauseIconFrom_, 0, easing::easeOutCubic(easing::progress(elapsed, exitMs)));
    }
    pauseMoving_ = elapsed < max(rebound::duration(rebound::kDigitRiseMs, pausePortrait_), iconMs);
}
bool MotionLayout::render(U8G2& d,const UiModel& m,TimeMs now,bool animate) {
    const uint8_t family=m.page==Page::Clock?1:
        (m.page==Page::Countdown||m.page==Page::Ready||m.page==Page::Paused?2:0);
    if(!family){reset();return false;}
    const unsigned rotation=unsigned(m.device.rotation);
    const bool portrait=rotation&1;
    const int logicalWidth=portrait?64:128;
    const bool clockReadyChange=initialized_ && animate &&
        ((page_==Page::Clock && m.page==Page::Ready) || (page_==Page::Ready && m.page==Page::Clock));
    const bool fresh=!initialized_ || (family_!=family && !clockReadyChange) || !animate;
    if (clockReadyChange) {
        clockReadyMoving_=true;
        clockReadyFrameAt_=now;
        clockReadySourceColonLit_=lastColonLit_;
        const unsigned timeLeft=m.page==Page::Ready ? kClockReadyMs-clockReadyAge_ : clockReadyAge_;
        clockReadyTargetColonLit_=(now+timeLeft)%1000<500;
    }
    if (fresh || (m.page!=Page::Clock && m.page!=Page::Ready)) clockReadyMoving_=false;
    if (clockReadyMoving_) {
        const unsigned delta=min(TimeMs(kClockReadyMs),now-clockReadyFrameAt_);
        const bool entering=m.page==Page::Ready;
        clockReadyAge_=entering ? clockReadyAge_+min(kClockReadyMs-clockReadyAge_,delta)
                                : clockReadyAge_-min(clockReadyAge_,delta);
        clockReadyMoving_=clockReadyAge_!=(entering?kClockReadyMs:0u);
        clockReadyFrameAt_=now;
    } else clockReadyAge_=family==2?kClockReadyMs:0;
    const float pageT=float(clockReadyAge_)/kClockReadyMs;
    const float fadeFraction=pageT<.5f ? 2*pageT*pageT : 1-2*(1-pageT)*(1-pageT);
    const float pull=1-(1-pageT)*(1-pageT);
    const bool startingCountdown = !fresh && page_ == Page::Ready && m.page == Page::Countdown;
    if (startingCountdown) {
        const uint32_t age = m.device.durationMs - m.device.remainingMs;
        readyExitUntil_ = now + (age < kReadyExitMs ? kReadyExitMs - age : 0);
    } else if (fresh || m.page != Page::Countdown) {
        readyExitUntil_ = 0;
    }
    const float timeLeft = 1.0f - easing::progress(readyExitElapsed(now), kReadyLabelMs);
    // easeOutQuad offset is 1-(1-t)^2; the baseline retains (1-t)^2.
    readyLabelHeight_ = m.page == Page::Ready ? 1 : timeLeft * timeLeft;
    updatePause(m.page, fresh, portrait, now);
    char first[8]="--",second[8]="--",date[16]="--/--";
    const char* weekday="---";
    int64_t value=m.remainingSeconds;
    bool valid=true;
    if(family==1 || clockReadyMoving_) {
        if(m.clock.valid) {
            const time_t epoch=time_t(m.clock.epochSeconds+8*3600);struct tm c;gmtime_r(&epoch,&c);
            snprintf(first,sizeof(first),"%02d",c.tm_hour);snprintf(second,sizeof(second),"%02d",c.tm_min);
            snprintf(date,sizeof(date),"%02d/%02d",c.tm_mon+1,c.tm_mday);
            const char* days[]={"SUN","MON","TUE","WED","THU","FRI","SAT"};weekday=days[c.tm_wday];
        }
    }
    if(family==1) {
        valid=m.clock.valid;value=m.clock.epochSeconds/60;
    } else {
        snprintf(first,sizeof(first),"%02lu",(unsigned long)(m.remainingSeconds/60));
        snprintf(second,sizeof(second),"%02lu",(unsigned long)(m.remainingSeconds%60));
    }
    // A common font in both layouts keeps long minute counts from swapping
    // glyph shape halfway through a turn.
    const uint8_t* font=family==2&&m.device.durationMs>=6000000u?u8g2_font_logisoso16_tn:u8g2_font_logisoso24_tn;
    const bool reflow=!fresh&&(strlen(first)!=firstLength_||strlen(second)!=secondLength_);
    const bool step=clockReadyChange || (!fresh&&valid&&previousValid_&&value!=previousValue_&&
        (family==1?value==previousValue_+1:value==previousValue_-1));
    const int direction=clockReadyChange ? (family==2?-1:1) : (family==1?-1:1);
    const bool selection=!fresh&&page_==Page::Ready&&m.page==Page::Ready&&value!=previousValue_;
    d.setDisplayRotation(U8G2_R0);
    if(selection&&atlasFont_!=font) {
        for(int n=0;n<10;++n){char ch[2]={char('0'+n),0};int aw,ah;glyph(d,ch,font,digitAtlas_[n],aw,ah);}
        atlasFont_=font;
    }
    d.setFont(font);
    const int ascent=d.getAscent(),height=d.getAscent()-d.getDescent()+1;
    char full[20];snprintf(full,sizeof(full),"%s:%s",first,second);
    const int leftWidth=d.getStrWidth(first),colonWidth=d.getStrWidth(":"),textWidth=d.getStrWidth(full);
    const int baseline=portrait?(family==1?53:59):43;
    Pose target[kNodes];
    auto pose=[&](int id,float x,float y,int w,int h,float alpha=1) {
        x+=(w-1)*.5f;y+=(h-1)*.5f;physical(x,y,rotation);
        target[id]={x,y,rotation*pi/2,alpha};
    };
    uint8_t bitmap[1024]={};int w=0,h=0;
    const char* groups[]={first,second};
    for(int group=0;group<2;++group) {
        const char* text=groups[group];
        float x=portrait?(logicalWidth-d.getStrWidth(text))/2:
            (128-textWidth)/2+(group?leftWidth+colonWidth:0);
        const int y=baseline+(portrait&&group?34:0)-ascent;
        for(int slot=0;slot<kDigits;++slot) {
            const int id=group*kDigits+slot,i=slot-(kDigits-int(strlen(text)));auto& digit=digits_[id];
            if(i<0) {
                if(fresh){digit.value=0;digit.moving=false;continue;}
                if(!fresh&&digit.value&&digit.value!=' ') {
                    uint8_t visible[128];digitImage(digit,now,direction,visible);
                    memcpy(digit.source,visible,sizeof(visible));memset(digit.target,0,sizeof(digit.target));
                    digit.value=' ';digit.started=now;digit.moving=step;
                }
                if(digit.moving&&now>=digit.started&&now-digit.started>=digit.duration)digit.moving=false;
                if(digit.moving)target[id]=current_[id];
                else {digit.value=0;digit.moving=false;}
                continue;
            }
            const char ch[2]={text[i],0};w=d.getStrWidth(ch)+2;h=height;
            uint8_t selectionSource[128];
            const bool selectionSourceValid=selection&&digit.value&&digit.width==w&&digit.height==h;
            if(selectionSourceValid)digitImage(digit,now,direction,selectionSource);
            // Digits fit the fixed 32x32 local cell storage.
            if(w*h>1024){reset();return false;}
            if(fresh||digit.width!=w||digit.height!=h||!digit.value) {
                glyph(d,ch,font,bitmap,w,h);
                digit.width=w;digit.height=h;digit.value=text[i];digit.moving=false;
                memcpy(digit.target,bitmap,(w*h+7)/8);memcpy(digit.source,bitmap,(w*h+7)/8);
            } else if(digit.value!=text[i] || selection) {
                glyph(d,ch,font,bitmap,w,h);
                uint8_t visible[128];digitImage(digit,now,direction,visible);
                memcpy(digit.source,visible,sizeof(visible));
                memcpy(digit.target,bitmap,(w*h+7)/8);
                digit.value=text[i];digit.started=now;digit.moving=step;
                digit.strip=false;digit.duration=kRollMs;digit.direction=direction;
                // A new roll near the busy middle waits briefly for landing;
                // a roll already underway keeps its own timeline.
                if(step&&!fresh&&(turning_||rotation!=rotation_))
                    digit.started=max(now,(rotation!=rotation_?now:turnStarted_)+TimeMs(kTurnMs*65/100));
                if(!step)memcpy(digit.source,digit.target,(w*h+7)/8);
            }
            if(selection) {
                uint32_t place=1;for(int n=i+1;n<int(strlen(text));++n)place*=10;
                const int64_t oldGroup=group?previousValue_%60:previousValue_/60;
                const int64_t newGroup=group?value%60:value/60;
                const int64_t delta=newGroup/place-oldGroup/place;
                if(delta) {
                    // Bound the visual travel to at most one extra revolution;
                    // the final digit is exact even for very distant presets.
                    const uint32_t distance=delta<0?-delta:delta;
                    const int base=int(oldGroup/place%10);
                    memcpy(digit.source,selectionSourceValid?selectionSource:digitAtlas_[base],128);
                    digit.base=base;digit.steps=min(distance,10u+distance%10);
                    digit.direction=delta>0?-1:1;digit.strip=true;digit.moving=true;
                    digit.started=now;digit.duration=520+min(180,int(digit.steps)*12);
                }
            }
            if(digit.moving&&now>=digit.started&&now-digit.started>=digit.duration)digit.moving=false;
            pose(id,x,y,w,h);x+=u8g2_GetGlyphWidth(d.getU8g2(),text[i]);
        }
    }
    d.setFont(font);w=d.getStrWidth(":")+2;h=height;
    pose(14,(128-textWidth)/2+leftWidth,baseline-ascent,w,h,portrait?0:1);
    auto small=[&](int id,const char* text,int base,float alpha) {
        d.setFont(u8g2_font_5x7_tf);w=d.getStrWidth(text)+2;h=d.getAscent()-d.getDescent()+1;
        pose(id,(logicalWidth-d.getStrWidth(text))/2,base-d.getAscent(),w,h,alpha);
    };
    small(15,weekday,portrait?16:10,family==1?1:0);
    small(16,date,portrait?119:61,family==1?1:0);
    small(17,"READY",portrait?19:13,readyLabelHeight_>0?1:0);
    pose(18,logicalWidth/2-7,portrait?100:45,14,10);
    const float remaining=family==2&&m.device.durationMs?clamp(float(m.device.remainingMs)/m.device.durationMs,0,1)*perimeter:0;
    if(fresh) {
        for(int i=0;i<kNodes;++i)from_[i]=to_[i]=current_[i]=target[i];
        arcStart_=arcTargetStart_=rotation*perimeter/4;arcEnd_=arcStart_+remaining;
        turning_=false;fraction_=1;
    } else if(clockReadyChange || rotation!=rotation_ || reflow || (m.page!=page_&&turning_&&!startingCountdown)) {
        const TimeMs oldEnd=turnStarted_+turnDuration_;
        turnDuration_=rotation!=rotation_?kTurnMs:
            (turning_?uint16_t(max(TimeMs(80),oldEnd>now?oldEnd-now:TimeMs(0))):(clockReadyChange?kClockReadyMs:kRollMs));
        for(int i=0;i<kNodes;++i) {
            from_[i]=current_[i];to_[i]=target[i];
            while(to_[i].angle-from_[i].angle>pi)to_[i].angle-=2*pi;
            while(to_[i].angle-from_[i].angle<-pi)to_[i].angle+=2*pi;
        }
        arcFromStart_=arcStart_;arcFromEnd_=arcEnd_;arcTargetStart_=rotation*perimeter/4;
        while(arcTargetStart_-arcFromStart_>perimeter/2)arcTargetStart_-=perimeter;
        while(arcTargetStart_-arcFromStart_<-perimeter/2)arcTargetStart_+=perimeter;
        turnStarted_=now;turning_=true;if(rotation!=rotation_)++turns_;
    } else if(!turning_) {
        for(int i=0;i<kNodes;++i)current_[i]=target[i];
        arcStart_=rotation*perimeter/4;arcEnd_=arcStart_+remaining;
    }
    fraction_=turning_?clamp(float(now-turnStarted_)/turnDuration_,0,1):1;
    if(turning_) {
        const float fade=easing::easeInOutQuart(fraction_);
        const float t=fade+easing::kLayoutRebound*easing::landingPulse(fraction_);
        const float a=from_[kDigits-1].angle,b=to_[kDigits-1].angle;
        const float ac=cosf(a),as=sinf(a),bc=cosf(b),bs=sinf(b);
        const float angle=mix(a,b,t),c=cosf(angle),s=sinf(angle);
        for(int i=0;i<kNodes;++i) {
            // Model values can change during a turn without restarting its
            // timeline. Glyph contents and roll timelines remain independent.
            const auto& source=from_[i];const auto& target=to_[i];
            const float ax=ac*(source.x-63.5f)+as*(source.y-31.5f),ay=-as*(source.x-63.5f)+ac*(source.y-31.5f);
            const float bx=bc*(target.x-63.5f)+bs*(target.y-31.5f),by=-bs*(target.x-63.5f)+bc*(target.y-31.5f);
            const float x=mix(ax,bx,t),y=mix(ay,by,t);
            current_[i]={63.5f+c*x-s*y,31.5f+s*x+c*y,angle,mix(source.alpha,target.alpha,fade)};
        }
        // The colon stays at its endpoint, independent of the moving digits.
        // If both endpoints are landscape, fade out at the old position first
        // and reveal at the new position; never transport lit pixels between.
        const Pose oldColon=from_[14],newColon=to_[14];
        if(newColon.alpha==0) {
            current_[14]=oldColon;current_[14].alpha=oldColon.alpha*(1-fade);
        } else if(oldColon.alpha==0) {
            current_[14]=newColon;current_[14].alpha=newColon.alpha*fade;
        } else if(fabsf(oldColon.angle-newColon.angle)>.01f ||
                  fabsf(oldColon.x-newColon.x)>.01f || fabsf(oldColon.y-newColon.y)>.01f) {
            current_[14]=fade<.5f?oldColon:newColon;
            current_[14].alpha=fade<.5f?oldColon.alpha*(1-2*fade):newColon.alpha*(2*fade-1);
        } else {
            current_[14]=newColon;current_[14].alpha=mix(oldColon.alpha,newColon.alpha,fade);
        }
        const float spring=back(fraction_);
        arcStart_=mix(arcFromStart_,arcTargetStart_,spring);
        arcEnd_=arcStart_+clamp(mix(arcFromEnd_-arcFromStart_,remaining,spring),0,perimeter);
        if(fraction_>=1)turning_=false;
    }
    if (clockReadyMoving_) arcEnd_=arcStart_+perimeter*easing::easeInOutQuart(pageT);
    rolling_=false;for(const auto& digit:digits_)rolling_|=digit.moving;
    initialized_=true;family_=family;rotation_=rotation;page_=m.page;previousValue_=value;previousValid_=valid;
    firstLength_=strlen(first);secondLength_=strlen(second);
    if(!turning_&&!rolling_&&!pauseMoving_&&!clockReadyMoving_) {
        lastColonLit_=!portrait && now%1000<500;
        return false;
    }
    // Apply pause displacement in the glyph's local vertical direction after
    // composing its turn. Keep unshifted poses for continuous turn retargeting.
    auto shiftDown=[](Pose p,float landscape,float portrait,float amount) {
        if (amount==0) return p;
        const float s=sinf(p.angle),c=cosf(p.angle);
        const float distance=mix(landscape,portrait,s*s)*amount;
        p.x-=s*distance;p.y+=c*distance;
        return p;
    };
    memset(composed_,0,sizeof(composed_));
    if(family==2 || clockReadyMoving_)ring(arcStart_,arcEnd_);
    for(int i=0;i<2*kDigits;++i)if(digits_[i].value) {
        digitImage(digits_[i],now,direction,bitmap);
        blit(bitmap,digits_[i].width,digits_[i].height,shiftDown(current_[i],-8,-14,pauseDigits_.position));
        if(cooperate_)cooperate_(context_);
    }
    // Quantize visibility in LOCAL pixel order, never with a screen-space
    // dither mask: rotation must not make isolated specks pop in/out.
    d.setFont(font);w=d.getStrWidth(":")+2;h=height;
    Pose colon=shiftDown(current_[14],-8,-14,pauseDigits_.position);
    if (clockReadyMoving_ && fabsf(from_[14].angle-to_[14].angle)<.01f &&
        fabsf(from_[14].x-to_[14].x)<.01f && fabsf(from_[14].y-to_[14].y)<.01f)
        colon.alpha*=fabsf(2*fadeFraction-1);
    if (clockReadyMoving_) {
        const bool firstHalf=m.page==Page::Ready ? pageT<.5f : pageT>.5f;
        if (!(firstHalf ? clockReadySourceColonLit_ : clockReadyTargetColonLit_)) colon.alpha=0;
    }
    const int count=int(clamp(floorf(colon.alpha*4+.5f),0,4));
    lastColonLit_=count>0;
    const bool compact=font==u8g2_font_logisoso16_tn;
    const float c=cosf(colon.angle),s=sinf(colon.angle);
    for(int dot=0;dot<2;++dot) {
        const float lx=(colonWidth-2)/2+.5f-(w-1)*.5f;
        const float ly=ascent-(dot?colonPixels::lowerOffset(compact):colonPixels::upperOffset(compact))+.5f-(h-1)*.5f;
        const int cx=lroundf(colon.x+c*lx-s*ly-.5f),cy=lroundf(colon.y+s*lx+c*ly-.5f);
        // Keep the tiny 2x2 dot on the physical pixel grid. Resampling a
        // rotated 2x2 bitmap could duplicate/drop pixels between the steps.
        for(int i=0;i<count;++i) {
            const int x=cx+colonPixels::dx[i],y=cy+colonPixels::dy[i];
            if(x>=0&&x<128&&y>=0&&y<64)composed_[(y/8)*128+x]|=1<<(y%8);
        }
    }
    glyph(d,weekday,u8g2_font_5x7_tf,bitmap,w,h);
    // Edge labels stay within the panel while the whole layout turns.
    auto fit=[&](Pose& p) {
        const float c=fabsf(cosf(p.angle)),s=fabsf(sinf(p.angle));
        const float ex=(c*(w-1)+s*(h-1))*.5f,ey=(s*(w-1)+c*(h-1))*.5f;
        p.x=clamp(p.x,ex,127-ex);p.y=clamp(p.y,ey,63-ey);
    };
    fit(current_[15]);
    Pose day=current_[15];
    if (clockReadyMoving_) day.alpha=1;
    blit(bitmap,w,h,day,clockReadyMoving_ ? lroundf(h*pull) : 0);
    glyph(d,date,u8g2_font_5x7_tf,bitmap,w,h);fit(current_[16]);
    Pose datePose=current_[16];
    if (clockReadyMoving_) datePose.alpha=1-fadeFraction;
    blit(bitmap,w,h,datePose);
    if (readyLabelHeight_ > 0 || clockReadyMoving_) {
        glyph(d,"READY",u8g2_font_5x7_tf,bitmap,w,h);
        Pose label=current_[17];
        fit(label);
        if (clockReadyMoving_) {
            // READY stays printed underneath as the weekday strip uncovers it.
            label.alpha=1;
            blit(bitmap,w,h,label,0,h-lroundf(h*pull));
        } else blit(bitmap,w,h,shiftDown(label,-13,-19,1-readyLabelHeight_));
    }
    memset(bitmap,0,32);
    for(int y=0;y<10;++y)for(int x=0;x<14;++x)if(x<4||x>=10)set(bitmap,x,y,14);
    if (pauseIcon_ > 0) blit(bitmap,14,10,shiftDown(current_[18],19,28,1-pauseIcon_));
    memcpy(d.getBufferPtr(),composed_,sizeof(composed_));return true;
}
}
#endif
