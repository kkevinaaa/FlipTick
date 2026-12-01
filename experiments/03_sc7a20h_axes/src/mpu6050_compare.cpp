// GY-521 comparison only: no SC7 register writes, no automatic boot sampling.
#include <Arduino.h>
#include <Wire.h>
#include <esp32-hal-i2c.h>
#include "mpu6050_config.h"

namespace {
struct Stat { uint32_t n=0, errors=0, maxUs=0; uint64_t sumUs=0; } stats[5];
struct Fault { uint32_t t,us; int err; uint8_t stage,reg,want,got; } faults[64];
bool measured=false;
uint32_t origin=0,nf=0,hist[256];
bool rd(uint8_t reg,uint8_t *data,size_t n,uint8_t stage=4) {
    size_t got=0;uint32_t start=micros();
    // MPU auto increments directly; do NOT OR register address with 0x80.
    int err=i2cWriteReadNonStop(0,kMpuAddress,&reg,1,data,n,20,&got);
    uint32_t us=micros()-start;
    if(measured){auto &s=stats[stage];++s.n;s.sumUs+=us;s.maxUs=max(s.maxUs,us);
        if(err||got!=n){++s.errors;
            if(nf<64)faults[nf]={start-origin,us,err,stage,reg,uint8_t(n),uint8_t(got)};
            ++nf;
        }
    }
    return err==ESP_OK&&got==n;
}
bool wr(uint8_t reg,uint8_t value){
    uint8_t b[2]={reg,value},actual=0;
    int err=i2cWrite(0,kMpuAddress,b,2,20);
    bool ok=err==0&&rd(reg,&actual,1)&&actual==value;
    Serial.printf("REG,%u,%u,%u,%d,%d\n",reg,value,actual,err,ok);return ok;
}
bool identity(){
    uint8_t id=0;bool ok=rd(0x75,&id,1);
    Serial.printf("IDENTITY,0x%02X,0x%02X,%d\n",kMpuAddress,id,ok);
    // Do not configure an unidentified/other device.
    return ok&&id==0x68;
}
bool configure(bool fast,uint32_t busHz=kMpuBusHz){
    uint32_t actualHz=0;
    if(i2cSetClock(0,busHz)!=ESP_OK||i2cGetClock(0,&actualHz)!=ESP_OK||actualHz!=busHz){
        Serial.println("CLOCK_FAIL");return false;
    }
    Serial.printf("CLOCK,%lu,%lu\n",(unsigned long)busHz,(unsigned long)actualHz);
    if(!identity())return false;
    uint8_t reset[]={0x6b,0x80};
    if(i2cWrite(0,kMpuAddress,reset,2,20)!=ESP_OK)return false;
    delay(100);
    // PLL X gyro reference; gyro remains on for standard-clock bring-up.
    // Only accelerometer data is used. This is NOT a low-power test.
    if(!wr(0x6b,1)||!wr(0x6c,0)||!wr(0x6a,0)||!wr(0x23,0)
      ||!wr(0x1a,3)||!wr(0x19,fast?4:19)||!wr(0x1b,0)||!wr(0x1c,0x10)
      ||!wr(0x37,0x20)||!wr(0x38,1))return false;
    // DLPF=3; accel bandwidth 44Hz. Latch DRDY, clear on INT_STATUS read.
    uint32_t start=millis();uint8_t data[6],s;
    while(millis()-start<1000){rd(0x3a,&s,1);rd(0x3b,data,6);delay(1);}
    return true;
}
int16_t word(uint8_t h,uint8_t l){return int16_t(uint16_t(h)<<8|l);}
void run(char cmd){
    const bool matrix=cmd>='E'&&cmd<='H';
    bool fast=matrix||cmd=='C'||cmd=='D',verbose=matrix||cmd=='B'||cmd=='D';
    const uint32_t busHz=(cmd=='G'||cmd=='H')?50000:kMpuBusHz;
    const uint32_t pollUs=(cmd=='F'||cmd=='H')?3000:1000;
    const uint32_t durationUs=matrix?60000000u:30000000u;
    if(!configure(fast,busHz)){Serial.println("ABORT,identity_or_configuration");return;}
    Serial.printf("META,mpu6050,%lu,%d,8,4096,dlpf3,gyro_on,INT_DRDY\n",(unsigned long)busHz,fast?200:50);
    Serial.printf("TIMING,%c,%lu,%lu,%lu\n",cmd,(unsigned long)busHz,
        (unsigned long)pollUs,(unsigned long)durationUs);
    Serial.printf("BEGIN,%c,%d,%d\n",cmd,fast?200:50,verbose);Serial.flush();
    for(auto &s:stats)s=Stat{};memset(hist,0,sizeof(hist));nf=0;
    uint32_t samples=0,prev=0,maxGap=0,maxWrite=0,last=micros();uint64_t sumWrite=0;
    double sums[3]={},sumNorm=0;origin=micros();measured=true;
    while(micros()-origin<durationUs){
        uint32_t now=micros();if(now-last<pollUs)continue;last=now;
        uint8_t s=0,data[6];int pinBefore=digitalRead(kMpuInt);
        if(!rd(0x3a,&s,1,0))continue;++hist[s];if(!(s&1))continue;
        if(!rd(0x3b,data,6,1))continue;
        int16_t x=word(data[0],data[1]),y=word(data[2],data[3]),z=word(data[4],data[5]);
        float gx=x/kMpuCountsPerG,gy=y/kMpuCountsPerG,gz=z/kMpuCountsPerG;
        sums[0]+=gx;sums[1]+=gy;sums[2]+=gz;sumNorm+=sqrtf(gx*gx+gy*gy+gz*gz);
        if(samples)maxGap=max(maxGap,now-prev);prev=now;++samples;
        if(verbose){uint32_t start=micros();
            Serial.printf("S,%c,%lu,%lu,%lu,%d,%d,%d,%u,%d,%d\n",cmd,(unsigned long)samples,
                (unsigned long)(now-origin),(unsigned long)(start-now),x,y,z,s,pinBefore,digitalRead(kMpuInt));
            uint32_t us=micros()-start;sumWrite+=us;maxWrite=max(maxWrite,us);
        }
    }
    uint32_t elapsed=micros()-origin;measured=false;
    for(int i=0;i<5;i++)Serial.printf("STAT,%c,%d,%lu,%lu,%llu,%lu\n",cmd,i,
        (unsigned long)stats[i].n,(unsigned long)stats[i].errors,
        (unsigned long long)stats[i].sumUs,(unsigned long)stats[i].maxUs);
    for(int i=0;i<256;i++)if(hist[i])Serial.printf("HIST,%c,%d,%lu\n",cmd,i,(unsigned long)hist[i]);
    for(uint32_t i=0;i<min(nf,uint32_t(64));i++){auto &f=faults[i];
        Serial.printf("FAULT,%c,%lu,%u,%u,%u,%u,%d,%lu\n",cmd,(unsigned long)f.t,
            f.stage,f.reg,f.want,f.got,f.err,(unsigned long)f.us);}
    if(samples)Serial.printf("MEAN_G,%c,%.6f,%.6f,%.6f,%.6f\n",cmd,
        sums[0]/samples,sums[1]/samples,sums[2]/samples,sumNorm/samples);
    Serial.printf("END,%c,%lu,%lu,%lu,%llu,%lu,%lu,%lu\n",cmd,(unsigned long)elapsed,
        (unsigned long)samples,(unsigned long)maxGap,(unsigned long long)sumWrite,
        (unsigned long)maxWrite,(unsigned long)nf,(unsigned long)(nf>64?nf-64:0));
}
}
void setup(){Serial.begin(115200);pinMode(kMpuInt,INPUT_PULLDOWN);
    Wire.begin(kMpuSda,kMpuScl,kMpuBusHz);Wire.setTimeOut(20);
    Serial.println("READY,mpu6050_compare_v1");}
void loop(){if(!Serial.available()){delay(1);return;}char c=Serial.read();
    if(c=='?')Serial.println("READY,mpu6050_compare_v1");
    else if(c=='i')identity();else if(c>='A'&&c<='H')run(c);
}
