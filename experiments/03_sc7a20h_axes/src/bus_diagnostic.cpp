// Isolated diagnostic: intentional waiting is confined to this experiment.
#include <Arduino.h>
#include <Wire.h>
#include <esp32-hal-i2c.h>
#include "capture_config.h"

namespace {
struct Stat { uint32_t n=0, failed=0, maxUs=0; uint64_t sumUs=0; } stats[5];
struct Fault { uint32_t t, us; int err; uint8_t stage, reg, want, got; } faults[64];
uint32_t nf=0, origin=0, hist[256], samples=0, prev=0, maxGap=0, maxWrite=0;
uint64_t sumWrite=0;
bool measuring=false;
bool streaming=false;
volatile uint32_t streamRises=0;
uint32_t streamSeq=0,streamPoll=0,streamStatusErrors=0,streamXyzErrors=0;
void IRAM_ATTR streamIrq(){if(digitalRead(kInt1Pin))++streamRises;}
int16_t word(const uint8_t *p) { return int16_t(uint16_t(p[0]) | uint16_t(p[1])<<8); }
bool readReg(uint8_t reg, uint8_t *p, size_t n, uint8_t stage) {
    uint8_t addr=n>1 ? reg|0x80 : reg;
    size_t got=0; uint32_t start=micros();
    // Same HAL transaction used by Wire.requestFrom; exposes raw esp_err_t.
    int err=i2cWriteReadNonStop(0,kCaptureAddress,&addr,1,p,n,20,&got);
    uint32_t us=micros()-start;
    if(measuring) {
        auto &s=stats[stage]; ++s.n; s.sumUs+=us; s.maxUs=max(s.maxUs,us);
        if(err || got!=n) {
            ++s.failed;
            if(nf<64) faults[nf]={start-origin,us,err,stage,reg,uint8_t(n),uint8_t(got)};
            ++nf;
        }
    }
    return err==ESP_OK && got==n;
}
bool wr(uint8_t reg,uint8_t value) {
    uint8_t b[2]={reg,value}, actual=0;
    int err=i2cWrite(0,kCaptureAddress,b,2,20);
    bool ok=err==0 && readReg(reg,&actual,1,4) && actual==value;
    Serial.printf("REG,%u,%u,%u,%d,%d\n",reg,value,actual,err,ok);
    return ok;
}
bool configure(uint8_t ctrl1,bool drdy=false,bool bdu=true) {
    uint8_t id=0,ver=0,c0=0;
    if(!readReg(0x0f,&id,1,4)||!readReg(0x70,&ver,1,4)||id!=0x11||ver!=0x28) return false;
    if(!wr(0x20,7)||!readReg(0x1f,&c0,1,4)||!wr(0x1f,c0&~0x73))return false;
    if(!wr(0x22,0)||!wr(0x25,0)||!wr(0x23,bdu?0xa0:0x20)||!wr(0x24,0)||!wr(0x2e,0)
       ||!wr(0x34,0)||!wr(0x38,0)||!wr(0x21,kMotionCtrl2)||!wr(0x30,kMotionCfg)
       ||!wr(0x32,kMotionThreshold)||!wr(0x33,0)||!wr(0x22,0x40)
       ||!wr(0x25,drdy?0x08:0x40)||!wr(0x20,ctrl1))return false;
    // Warm-up drains data for one second, excluded from measurements.
    uint32_t start=millis(); uint8_t data[6];
    while(millis()-start<1000) { readReg(0x28,data,6,1); delay(1); }
    return true;
}
void resetStats() {
    for(auto &s:stats)s=Stat{};
    memset(hist,0,sizeof(hist)); nf=samples=prev=maxGap=maxWrite=0; sumWrite=0;
    origin=micros(); measuring=true;
}
void endStats(char cmd,uint32_t elapsed) {
    measuring=false;
    for(int i=0;i<5;i++)Serial.printf("STAT,%c,%d,%lu,%lu,%llu,%lu\n",cmd,i,
        (unsigned long)stats[i].n,(unsigned long)stats[i].failed,
        (unsigned long long)stats[i].sumUs,(unsigned long)stats[i].maxUs);
    for(int i=0;i<256;i++)if(hist[i])Serial.printf("HIST,%c,%d,%lu\n",cmd,i,(unsigned long)hist[i]);
    for(uint32_t i=0;i<min(nf,uint32_t(64));i++){
        const auto &f=faults[i];Serial.printf("FAULT,%c,%lu,%u,%u,%u,%u,%d,%lu\n",cmd,
        (unsigned long)f.t,f.stage,f.reg,f.want,f.got,f.err,(unsigned long)f.us);
    }
    Serial.printf("END,%c,%lu,%lu,%lu,%llu,%lu,%lu,%lu\n",cmd,(unsigned long)elapsed,
        (unsigned long)samples,(unsigned long)maxGap,(unsigned long long)sumWrite,
        (unsigned long)maxWrite,(unsigned long)nf,(unsigned long)(nf>64?nf-64:0));
}
void loadTest(char cmd) {
    bool fast=cmd=='C'||cmd=='D'||cmd=='E'||cmd=='F', verbose=cmd=='B'||cmd=='D'||cmd=='E'||cmd=='F';
    const uint32_t pollUs=cmd=='F'?3000:1000;
    const uint32_t durationUs=(cmd=='E'||cmd=='F')?60000000u:30000000u;
    if(!configure(fast?0x67:0x47)){Serial.println("ABORT,config");return;}
    if((cmd=='E'||cmd=='F')&&!wr(0x25,0)){Serial.println("ABORT,config");return;}
    Serial.printf("TIMING,%c,100000,%lu,%lu\n",cmd,(unsigned long)pollUs,(unsigned long)durationUs);
    Serial.printf("BEGIN,%c,%d,%d\n",cmd,fast?200:50,verbose); Serial.flush();
    resetStats(); uint32_t last=micros();
    while(micros()-origin<durationUs) {
        uint32_t now=micros(); if(now-last<pollUs)continue; last=now;
        uint8_t status=0,data[6],src=0;
        if(!readReg(0x27,&status,1,0))continue;
        ++hist[status]; if(!(status&8))continue;
        bool xyz=readReg(0x28,data,6,1);
        bool source=xyz && readReg(0x31,&src,1,2);
        if(!xyz)continue;
        if(samples)maxGap=max(maxGap,now-prev);prev=now;++samples;
        if(verbose){
            uint32_t w=micros();
            Serial.printf("S,%c,%lu,%lu,%lu,%d,%d,%d,%u,%u,%d,%d,%d,0,0,0\n",cmd,
                (unsigned long)samples,(unsigned long)(now-origin),(unsigned long)(w-now),
                word(data),word(data+2),word(data+4),status,src,source,
                digitalRead(kInt1Pin),digitalRead(kInt2Pin));
            uint32_t us=micros()-w;sumWrite+=us;maxWrite=max(maxWrite,us);
        }
    }
    endStats(cmd,micros()-origin);
}
struct Probe { uint32_t t,us; uint8_t phase,pre,post,pinBefore,pinAfter; bool ok; int16_t x,y,z; } probes[30];
void takeProbe(uint8_t index,uint8_t phase){
    auto &p=probes[index];p=Probe{};p.phase=phase;p.t=micros()-origin;
    p.pinBefore=digitalRead(kInt2Pin);
    uint8_t data[6]={};
    bool a=readReg(0x27,&p.pre,1,0), b=readReg(0x28,data,6,1);
    bool c=readReg(0x27,&p.post,1,3);
    p.ok=a&&b&&c;p.pinAfter=digitalRead(kInt2Pin);
    p.x=word(data);p.y=word(data+2);p.z=word(data+4);p.us=micros()-origin-p.t;
}
void probeTest(char cmd){
    if(!configure(0x37,true,cmd!='q')){Serial.println("ABORT,config");return;}
    Serial.printf("BEGIN,%c,25,0\n",cmd);Serial.flush();resetStats();
    for(int i=0;i<10;i++){
        delay(5);takeProbe(i*3,0);
        delay(120);takeProbe(i*3+1,1);
        delay(5);takeProbe(i*3+2,2);
    }
    uint32_t elapsed=micros()-origin;measuring=false;
    for(int i=0;i<30;i++){auto &p=probes[i];
        Serial.printf("PROBE,%c,%d,%u,%lu,%u,%u,%u,%u,%d,%d,%d,%d,%lu\n",cmd,i,p.phase,
            (unsigned long)p.t,p.pre,p.post,p.pinBefore,p.pinAfter,p.ok,p.x,p.y,p.z,(unsigned long)p.us);
    }
    endStats(cmd,elapsed);
}
void freshTest(char cmd){
    if(!configure(0x37,true,cmd!='s')){Serial.println("ABORT,config");return;}
    Serial.printf("BEGIN,%c,25,0\n",cmd);Serial.flush();resetStats();
    uint32_t waits[20];uint8_t initial[20];
    uint8_t discard[6];readReg(0x28,discard,6,1);
    for(int i=0;i<20;i++){
        initial[i]=digitalRead(kInt2Pin);uint32_t start=micros();
        while(!digitalRead(kInt2Pin) && micros()-start<100000u){}
        waits[i]=micros()-start;takeProbe(i,3);
    }
    uint32_t elapsed=micros()-origin;measuring=false;
    for(int i=0;i<20;i++){auto &p=probes[i];
        Serial.printf("FRESH,%c,%d,%lu,%u,%lu,%u,%u,%u,%u,%d,%d,%d,%d,%lu\n",cmd,i,
            (unsigned long)waits[i],initial[i],(unsigned long)p.t,p.pre,p.post,
            p.pinBefore,p.pinAfter,p.ok,p.x,p.y,p.z,(unsigned long)p.us);
    }
    endStats(cmd,elapsed);
}
void startStream(){
    if(!configure(0x67)||!wr(0x25,0)){Serial.println("ABORT,stream_configuration");return;}
    streamSeq=streamRises=streamStatusErrors=streamXyzErrors=0;streamPoll=micros();
    attachInterrupt(digitalPinToInterrupt(kInt1Pin),streamIrq,CHANGE);
    streaming=true;Serial.println("STREAM,SC7A20H,200,3000,4096,INT1_GPIO1");
}
void tickStream(){
    uint32_t now=micros();if(now-streamPoll<3000)return;streamPoll=now;
    uint8_t status=0,data[6];
    if(!readReg(0x27,&status,1,0)){++streamStatusErrors;Serial.println("STREAM_FAULT,status");return;}
    if(!(status&8))return;
    if(!readReg(0x28,data,6,1)){++streamXyzErrors;Serial.println("STREAM_FAULT,xyz");return;}
    Serial.printf("V,%lu,%lu,%d,%d,%d,%u,%d,%lu,%lu,%lu\n",(unsigned long)streamSeq++,
        (unsigned long)millis(),word(data),word(data+2),word(data+4),status,digitalRead(kInt1Pin),
        (unsigned long)streamRises,(unsigned long)streamStatusErrors,(unsigned long)streamXyzErrors);
}
}
void setup(){Serial.begin(115200);pinMode(kInt1Pin,INPUT_PULLDOWN);pinMode(kInt2Pin,INPUT_PULLDOWN);
    Wire.begin(kCaptureSda,kCaptureScl,kCaptureBusHz);Wire.setTimeOut(20);delay(100);
    Serial.println("READY,bus_diagnostic_v1");}
void loop(){
    if(Serial.available()){
        char c=Serial.read();
        if(c=='?')Serial.println("READY,bus_diagnostic_v1");
        else if(c=='x'){streaming=false;detachInterrupt(digitalPinToInterrupt(kInt1Pin));Serial.println("STREAM_STOP");}
        else if(!streaming){
            if(c=='v')startStream();
            else if(c=='p'||c=='q')probeTest(c);
            else if(c=='r'||c=='s')freshTest(c);
            else if(c>='A'&&c<='F')loadTest(c);
        }
    }
    if(streaming)tickStream();else delay(1);
}
