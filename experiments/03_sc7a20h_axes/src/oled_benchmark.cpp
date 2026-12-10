// Display-only diagnostics. Sensor remains connected but is not polled.
#include <Arduino.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "test_config.h"
namespace {
U8G2_SSD1306_128X64_NONAME_F_HW_I2C oled(U8G2_R0,U8X8_PIN_NONE);
uint8_t address=0;
uint32_t errors=0,busHz=100000,phase=0;
bool ready=false,mixed=false;
uint32_t modeStart=0;
uint32_t diagnosticUntil=0;
uint8_t bytes(u8x8_t*,uint8_t msg,uint8_t n,void* p){
    switch(msg){
    case U8X8_MSG_BYTE_INIT:return 1;
    case U8X8_MSG_BYTE_START_TRANSFER:Wire.beginTransmission(address);return 1;
    case U8X8_MSG_BYTE_SEND:if(Wire.write((uint8_t*)p,n)!=n){++errors;return 0;}return 1;
    case U8X8_MSG_BYTE_END_TRANSFER:if(Wire.endTransmission()){++errors;return 0;}return 1;
    case U8X8_MSG_BYTE_SET_DC:return 1;
    default:return 0;
    }
}
void spatial(){
    oled.sendF("c",0xa4); // Resume RAM after the all-pixels-on diagnostic.
    oled.clearBuffer();oled.setFont(u8g2_font_5x7_tf);
    oled.drawStr(1,8,"SPATIAL: pixel patterns");
    const uint8_t bayer[2][2]={{0,2},{3,1}};
    for(int level=0;level<5;++level){
        int x0=2+level*25;
        for(int y=17;y<51;++y)for(int x=x0;x<x0+23;++x)
            if(bayer[y&1][x&1]<level)oled.drawPixel(x,y);
        oled.setCursor(x0,62);oled.print(level*25);
    }
    oled.sendBuffer();
}
void temporal(){
    oled.clearBuffer();oled.setFont(u8g2_font_5x7_tf);
    oled.drawStr(1,8,"TEMPORAL: may flicker");
    for(int level=0;level<5;++level){
        if((phase%4)<unsigned(level))oled.drawBox(2+25*level,17,23,34);
        oled.setCursor(2+25*level,62);oled.print(level*25);
    }
    oled.sendBuffer();++phase;
}
void benchmark(uint32_t hz){
    Wire.setClock(hz);busHz=hz;
    uint32_t before=errors,frames=0,minUs=UINT32_MAX,maxUs=0;uint64_t sum=0;
    uint32_t start=micros();
    while(uint32_t(micros()-start)<8000000u){
        oled.clearBuffer();oled.setFont(u8g2_font_5x7_tf);
        oled.setCursor(1,9);oled.print(hz/1000);oled.print(" kHz FULL FRAME");
        oled.drawFrame(0,14,128,50);oled.drawBox(1+(frames%110),25,16,24);
        uint32_t t=micros(),e=errors;oled.sendBuffer();uint32_t dt=micros()-t;
        minUs=min(minUs,dt);maxUs=max(maxUs,dt);sum+=dt;
        if(errors!=e)break;
        ++frames;delay(1);
    }
    uint32_t elapsed=micros()-start;
    Serial.printf("BENCH,hz=%lu,frames=%lu,elapsed_us=%lu,fps=%.3f,mean_send_us=%.1f,min_send_us=%lu,max_send_us=%lu,errors=%lu\n",
        (unsigned long)hz,(unsigned long)frames,(unsigned long)elapsed,
        frames*1000000.0/elapsed,frames?double(sum)/frames:0,
        (unsigned long)minUs,(unsigned long)maxUs,(unsigned long)(errors-before));
}
void help(){Serial.println("READY,oled_benchmark; r=8s at 100k + 8s at 400k; g=spatial; m=alternate spatial/temporal every 8s; w=RAM white 30s; a=all pixels ON ignoring black RAM 30s; 0=stop on spatial; ?=help");}
}
void setup(){
    Serial.begin(115200);Serial.setTxTimeoutMs(100);Wire.setBufferSize(256);
    Wire.begin(kSdaPin,kSclPin,100000);Wire.setTimeOut(30);delay(300);
    for(uint8_t a:{uint8_t(0x3c),uint8_t(0x3d)}){
        Wire.beginTransmission(a);if(Wire.endTransmission()==0){
            if(address){address=0;break;}address=a;
        }
    }
    if(!address){Serial.println("FAIL,OLED address missing/ambiguous");return;}
    oled.getU8x8()->byte_cb=bytes;oled.setI2CAddress(address<<1);
    oled.begin();oled.setContrast(64);ready=errors==0;
    if(ready)spatial();help();
}
void loop(){
    if(Serial.available()){
        char c=Serial.read();
        if(c=='?')help();
        else if(ready && (c=='w'||c=='a')){
            mixed=false;Wire.setClock(100000);busHz=100000;
            oled.sendF("c",0xa4);oled.setPowerSave(0);oled.clearBuffer();
            if(c=='w')oled.drawBox(0,0,128,64);
            oled.sendBuffer();
            if(c=='a')oled.sendF("c",0xa5); // Bypass pixel RAM; compare the same physical rows.
            diagnosticUntil=millis()+30000;
            Serial.printf("PIXELS,mode=%s,bus=100000,contrast=64,timeout_ms=30000,errors=%lu\n",
                c=='w'?"RAM_WHITE":"ALL_ON_BLACK_RAM",(unsigned long)errors);
        }
        else if(ready && c=='r'){
            mixed=false;benchmark(100000);uint32_t before=errors;benchmark(400000);
            if(errors!=before){Wire.setClock(100000);busHz=100000;}
            spatial();Serial.printf("BENCH_DONE,bus=%lu,total_errors=%lu\n",(unsigned long)busHz,(unsigned long)errors);
        }else if(ready && c=='m'){mixed=true;modeStart=millis();phase=0;spatial();Serial.println("MODE,SPATIAL");}
        else if(ready && (c=='g'||c=='0')){mixed=false;spatial();Serial.println("MODE,SPATIAL");}
    }
    if(diagnosticUntil && int32_t(millis()-diagnosticUntil)>=0){
        diagnosticUntil=0;spatial();Serial.println("PIXELS,timeout,resumed_spatial");
    }
    static uint32_t lastStage=0,lastReport=0,prevPhase=0;
    if(mixed){
        uint32_t stage=(millis()-modeStart)/8000;
        if(stage!=lastStage){lastStage=stage;Serial.println(stage%2?"MODE,TEMPORAL":"MODE,SPATIAL");if(!(stage%2))spatial();}
        if(stage%2)temporal();
        if(millis()-lastReport>=1000){
            uint32_t now=millis();
            Serial.printf("GRAY,stage=%s,phase_fps=%.2f,cycle_hz=%.2f,errors=%lu\n",stage%2?"TEMPORAL":"SPATIAL",
                (phase-prevPhase)*1000.0/(now-lastReport),(phase-prevPhase)*250.0/(now-lastReport),(unsigned long)errors);
            lastReport=now;prevPhase=phase;
        }
    }
    delay(1);
}
