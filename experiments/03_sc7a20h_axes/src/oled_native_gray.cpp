// Native SSD1327 4-bit grayscale protocol trial. No dithering or animation.
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_SSD1327.h>
#include "test_config.h"
namespace {
Adafruit_SSD1327 oled(128,128,&Wire,-1,100000,100000);
uint8_t address=0;uint32_t errors=0;bool active=false;
bool tx(uint8_t control,const uint8_t *data,size_t n){
    Wire.beginTransmission(address);Wire.write(control);
    bool complete=Wire.write(data,n)==n;
    uint8_t status=Wire.endTransmission();
    if(!complete||status){++errors;return false;}return true;
}
bool command(const uint8_t *p,size_t n){return tx(0,p,n);}
void render(bool reverse=false){
    if(!active){Serial.println("NOT_INITIALIZED");return;}
    oled.clearDisplay();oled.setTextSize(1);oled.setTextColor(15);
    // Repeat in each half so a 64-row window can see an entire test pattern.
    for(int y0=0;y0<128;y0+=64){
        oled.setCursor(1,y0+1);oled.print("NATIVE 16 LEVELS");
        for(int level=0;level<16;++level)
            oled.fillRect(level*8,y0+13,8,23,reverse?15-level:level);
        for(int level=0;level<4;++level)
            oled.fillRect(level*32,y0+41,30,15,reverse?15-level*5:level*5);
        oled.drawRect(0,y0+12,128,25,15);
    }
    uint8_t window[]={0x15,0,63,0x75,0,127};
    uint32_t before=errors;
    if(command(window,sizeof(window))){
        auto p=oled.getBuffer();
        for(size_t offset=0;offset<8192;offset+=32)
            if(!tx(0x40,p+offset,32))break;
    }
    Serial.printf("STATIC_SENT,reverse=%d,write_errors=%lu,total_errors=%lu; visually verify solid grayscale, not stripes\n",
        reverse,(unsigned long)(errors-before),(unsigned long)errors);
}
void init(uint8_t rows){
    active=false;
    if(!address){Serial.println("NO_OLED");return;}
    bool ok=oled.begin(address,false);
    // Library reference init uses 128 rows; explicitly test 64/128 multiplex.
    uint8_t setup[]={0xae,0xa8,uint8_t(rows-1),0xa1,0,0xa2,0,0xb9,0x81,0x2f,0xa4,0xaf};
    active=ok && command(setup,sizeof(setup));
    Serial.printf("PROFILE,SSD1327,rows=%u,init_return=%d,active=%d\n",rows,ok,active);
    render();
}
}
void setup(){
    Serial.begin(115200);Serial.setTxTimeoutMs(100);
    Wire.setBufferSize(256);Wire.begin(kSdaPin,kSclPin,100000);Wire.setTimeOut(30);delay(300);
    Wire.beginTransmission(0x3c);if(!Wire.endTransmission())address=0x3c;
    Serial.printf("READY,native_gray,address=0x%02X; 6=64 rows, 8=128 rows, g=gradient, r=reverse\n",address);
}
void loop(){
    if(Serial.available()){
        char c=Serial.read();
        if(c=='6')init(64);else if(c=='8')init(128);
        else if(c=='g')render();else if(c=='r')render(true);
    }
    delay(2);
}
