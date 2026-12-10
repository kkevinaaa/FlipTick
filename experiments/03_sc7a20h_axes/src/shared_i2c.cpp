// Shared-bus diagnostic; legacy profiles plus opt-in 400k/1MHz measurements.
#include <Arduino.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <esp32-hal-i2c.h>
#include <esp32-hal-cpu.h>
#include <soc/i2c_struct.h>
#include "test_config.h"

namespace {
U8G2_SSD1306_128X64_NONAME_F_HW_I2C mono(U8G2_R0, U8X8_PIN_NONE);
U8G2_SSD1327_MIDAS_128X128_F_HW_I2C gray(U8G2_R0, U8X8_PIN_NONE);
U8G2 *screen = nullptr;
uint8_t oledAddress = 0;
bool sensorReady = false, haveSample = false;
uint32_t sensorErrors = 0, oledErrors = 0, samples = 0, frames = 0;
uint32_t lastPoll = 0, lastSample = 0, maxGap = 0, lastFrame = 0, lastReport = 0;
float xyz[3] = {};

// Keep one Wire instance, fixed GPIO4/5 (100 kHz outside benchmark commands).
// Count actual OLED writes;
// ACK to an address alone is not evidence of a successful refresh.
uint8_t oledBytes(u8x8_t *, uint8_t msg, uint8_t n, void *p) {
    switch (msg) {
    case U8X8_MSG_BYTE_INIT: return 1;
    case U8X8_MSG_BYTE_START_TRANSFER: Wire.beginTransmission(oledAddress); return 1;
    case U8X8_MSG_BYTE_SEND:
        if (Wire.write(static_cast<uint8_t *>(p), n) != n) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_END_TRANSFER:
        if (Wire.endTransmission() != 0) { ++oledErrors; return 0; }
        return 1;
    case U8X8_MSG_BYTE_SET_DC: return 1;
    default: return 0;
    }
}
bool readReg(uint8_t reg, uint8_t *p, size_t n) {
    uint8_t start = n > 1 ? reg | 0x80 : reg;
    size_t got = 0;
    int err = i2cWriteReadNonStop(0, kAddress, &start, 1, p, n, 30, &got);
    if (err || got != n) { ++sensorErrors; return false; }
    return true;
}
bool writeChecked(uint8_t reg, uint8_t val) {
    uint8_t data[2] = {reg, val}, actual = 0;
    if (i2cWrite(0, kAddress, data, 2, 30)) { ++sensorErrors; return false; }
    if (!readReg(reg, &actual, 1)) return false;
    if (actual != val) { ++sensorErrors; return false; }
    return true;
}
bool initSensor() {
    haveSample = false;
    uint8_t id = 0, ver = 0, c0 = 0;
    if (!readReg(0x0f, &id, 1) || !readReg(0x70, &ver, 1)) return false;
    Serial.printf("IDENTITY,0x%02X,0x%02X\n", id, ver);
    if (id != kWhoAmI || ver != kVersion) return false;
    return writeChecked(0x20, 7) && readReg(0x1f, &c0, 1)
        && writeChecked(0x1f, c0 & ~0x73) && writeChecked(0x21, 0)
        && writeChecked(0x22, 0) && writeChecked(0x23, kCtrl4)
        && writeChecked(0x24, 0) && writeChecked(0x25, 0)
        && writeChecked(0x2e, 0) && writeChecked(0x20, kCtrl1);
}
bool ack(uint8_t address) {
    Wire.beginTransmission(address);
    return Wire.endTransmission() == 0;
}
void scan() {
    Serial.printf("BUS,SDA=%d,SCL=%d,100000Hz\n", digitalRead(kSdaPin), digitalRead(kSclPin));
    for (uint8_t a = 8; a < 0x78; ++a)
        if (ack(a)) Serial.printf("ACK,0x%02X\n", a);
    bool a = ack(0x3c), b = ack(0x3d);
    oledAddress = a != b ? (a ? 0x3c : 0x3d) : 0;
    Serial.printf("OLED_ADDRESS,0x%02X (0 means missing or ambiguous)\n", oledAddress);
}
void help() {
    Serial.println("s=scan (stops display); i=reinit sensor; 1=trial SSD1306 128x64;");
    Serial.println("2=trial SSD1327 MIDAS 128x128; 0=stop display; ?=help");
    Serial.println("Power-cycle before changing controller profile. No external SDA/SCL pullups added.");
    Serial.println("No controller is auto-identified. Screen stays uninitialized until 1 or 2.");
    Serial.println("b=400k/1MHz benchmark suite; B=reverse suite; T=30s mixed page/30fps check");
}
void startDisplay(char mode) {
    screen = nullptr;
    if (!oledAddress) { Serial.println("OLED_NOT_SELECTED: run s/check wiring"); return; }
    U8G2 *candidate = mode == '1' ? static_cast<U8G2 *>(&mono) : static_cast<U8G2 *>(&gray);
    candidate->setI2CAddress(oledAddress << 1);
    candidate->getU8x8()->byte_cb = oledBytes;
    uint32_t before = oledErrors;
    candidate->begin();
    candidate->setContrast(64);
    if (oledErrors != before) { Serial.println("OLED_INIT_WRITE_FAILED"); return; }
    screen = candidate;
    Serial.printf("TRIAL_PROFILE,%c (visual confirmation required)\n", mode);
}
void pollSensor() {
    uint32_t now = millis();
    if (!sensorReady || now - lastPoll < 10) return;
    lastPoll = now;
    uint8_t status = 0, data[6];
    if (!readReg(0x27, &status, 1) || !(status & 8)) return;
    if (!readReg(0x28, data, 6)) return;
    for (int i = 0; i < 3; ++i)
        xyz[i] = int16_t(uint16_t(data[2*i]) | uint16_t(data[2*i+1]) << 8) / kRawCountsPerG;
    if (haveSample) maxGap = max(maxGap, now - lastSample);
    haveSample = true; lastSample = now; ++samples;
}
void draw() {
    screen->clearBuffer();
    screen->setFont(u8g2_font_5x7_tf);
    screen->drawFrame(0, 0, screen->getDisplayWidth(), screen->getDisplayHeight());
    screen->setCursor(4, 10); screen->print(screen == &mono ? "SSD1306? 128x64" : "SSD1327? 128x128");
    char line[40];
    if (!haveSample || millis() - lastSample > 1000) {
        screen->drawStr(4, 23, "SENSOR MISSING/STALE");
    } else {
        snprintf(line, sizeof(line), "X%+.2f Y%+.2f", xyz[0], xyz[1]); screen->drawStr(4, 23, line);
        snprintf(line, sizeof(line), "Z%+.2f g", xyz[2]); screen->drawStr(4, 34, line);
    }
    snprintf(line, sizeof(line), "E S%lu D%lu", (unsigned long)sensorErrors, (unsigned long)oledErrors);
    screen->drawStr(4, 45, line);
    screen->drawBox(4 + frames % 110, 53, 7, 5);
    if (screen == &gray) screen->drawStr(4, 119, "BOTTOM 128 - trial");
    uint32_t before = oledErrors;
    screen->sendBuffer();
    if (before == oledErrors) ++frames;
    else { Serial.println("OLED_FRAME_FAILED: stopped; retry after checking wiring"); screen = nullptr; }
}

// One-off shared-bus measurements. Same pixels and 1024 bytes per frame in
// full/page cases; the only difference is where sensor transactions can run.
struct BenchMode { const char* name; uint32_t oledHz,sensorHz; bool pages; uint16_t fps; };
const BenchMode benchModes[] = {
    {"sensor400",0,400000,false,0},
    {"oled400",400000,0,false,0},
    {"oled1000",1000000,0,false,0},
    {"full400",400000,400000,false,0},
    {"pages400",400000,400000,true,0},
    {"full1000",1000000,1000000,false,0},
    {"pages1000",1000000,1000000,true,0},
    {"mixed_full",1000000,400000,false,0},
    {"mixed_pages",1000000,400000,true,0},
    {"pages1000_30fps",1000000,1000000,true,30},
    {"mixed_pages_30fps",1000000,400000,true,30},
};
struct BenchTrace { uint32_t us; int16_t raw[3]; };
BenchTrace benchTrace[2048];
struct BenchStats {
    uint32_t frames=0,reads=0,status=0,clockSwitches=0,clockErrors=0,identityErrors=0;
    uint32_t maxGap=0,over30=0,over40=0,firstSample=0,lastSample=0,lastPoll=0;
    uint32_t maxSpan=0,minSpan=UINT32_MAX,maxWrite=0,traceCount=0,traceDropped=0;
    uint32_t sameRaw=0,maxSameRun=0,sameRun=0,rawAlignmentErrors=0;
    uint64_t spanSum=0,writeSum=0;
    int16_t previous[3]={};
} bench;
bool benchClock(uint32_t hz) {
    if(Wire.getClock()==hz)return true;
    ++bench.clockSwitches;
    if(!Wire.setClock(hz)||Wire.getClock()!=hz) {++bench.clockErrors;return false;}
    return true;
}
void clockReport(uint32_t hz) {
    benchClock(hz);
    const uint32_t source=I2C0.clk_conf.sclk_sel?20000000u:getXtalFrequencyMhz()*1000000u;
    const uint32_t divider=I2C0.clk_conf.sclk_div_num+1;
    const uint32_t low=I2C0.scl_low_period.period+1;
    const uint32_t high=I2C0.scl_high_period.period+I2C0.scl_high_period.scl_wait_high_period;
    Serial.printf("{\"type\":\"clock\",\"requested_hz\":%lu,\"driver_hz\":%lu,\"source_hz\":%lu,\"divider\":%lu,\"low\":%lu,\"high\":%lu,\"register_nominal_hz\":%lu}\n",
        (unsigned long)hz,(unsigned long)Wire.getClock(),(unsigned long)source,(unsigned long)divider,
        (unsigned long)low,(unsigned long)high,(unsigned long)(source/divider/(low+high)));
}
void benchIdentity(uint32_t hz) {
    benchClock(hz);uint8_t id=0,ver=0,c1=0,c4=0;
    if(!readReg(0x0f,&id,1)||!readReg(0x70,&ver,1)||!readReg(0x20,&c1,1)||!readReg(0x23,&c4,1)||
       id!=kWhoAmI||ver!=kVersion||c1!=kCtrl1||c4!=kCtrl4)++bench.identityErrors;
}
void benchPoll(uint32_t hz,uint32_t origin) {
    const uint32_t now=micros();
    if(!hz || now-bench.lastPoll<1000)return;
    bench.lastPoll=now;
    if(!benchClock(hz))return;
    uint8_t status=0,bytes[6];++bench.status;
    if(!readReg(0x27,&status,1)||!(status&8))return;
    if(!readReg(0x28,bytes,6))return;
    const uint32_t stamp=micros();int16_t value[3];
    for(int i=0;i<3;++i)value[i]=int16_t(uint16_t(bytes[2*i])|uint16_t(bytes[2*i+1])<<8);
    if(bench.reads) {
        const uint32_t gap=stamp-bench.lastSample;
        bench.maxGap=max(bench.maxGap,gap);if(gap>30000)++bench.over30;if(gap>40000)++bench.over40;
        if(!memcmp(value,bench.previous,sizeof(value))) {++bench.sameRaw;++bench.sameRun;}
        else bench.sameRun=0;
        bench.maxSameRun=max(bench.maxSameRun,bench.sameRun);
    } else bench.firstSample=stamp;
    for(int i=0;i<3;++i)if(uint16_t(value[i])&15)++bench.rawAlignmentErrors;
    memcpy(bench.previous,value,sizeof(value));bench.lastSample=stamp;++bench.reads;
    if(bench.traceCount<2048) {
        auto& t=benchTrace[bench.traceCount++];t.us=stamp-origin;memcpy(t.raw,value,sizeof(value));
    } else ++bench.traceDropped;
}
void benchPattern(uint32_t frame,const BenchMode& mode) {
    mono.clearBuffer();auto* buffer=mono.getBufferPtr();
    for(int page=0;page<8;++page)for(int x=0;x<128;++x)
        buffer[page*128+x]=(((x+frame*3)/8+page)&1)?0x55:0xaa;
    mono.setDrawColor(0);mono.drawBox(0,0,128,12);mono.setDrawColor(1);
    mono.setFont(u8g2_font_5x7_tf);mono.setCursor(0,9);mono.print(mode.name);
}
void runBench(const BenchMode& mode,uint32_t seconds) {
    bench=BenchStats{};
    if(mode.oledHz)clockReport(mode.oledHz);
    if(mode.sensorHz)clockReport(mode.sensorHz);
    const uint32_t sensorBefore=sensorErrors,oledBefore=oledErrors;
    if(mode.sensorHz)benchIdentity(mode.sensorHz);
    Serial.printf("{\"type\":\"begin\",\"case\":\"%s\",\"seconds\":%lu}\n",mode.name,(unsigned long)seconds);
    Serial.flush();
    const uint32_t origin=micros();uint32_t nextFrame=origin,nextIdentity=origin+1000000;
    bool aborted=false;
    while(uint32_t(micros()-origin)<seconds*1000000u) {
        benchPoll(mode.sensorHz,origin);
        const uint32_t now=micros();
        if(mode.sensorHz && int32_t(now-nextIdentity)>=0) {benchIdentity(mode.sensorHz);nextIdentity=now+1000000;}
        if(mode.oledHz && (!mode.fps||int32_t(now-nextFrame)>=0)) {
            benchPattern(bench.frames,mode);const uint32_t frameStart=micros(),errorStart=oledErrors;
            uint32_t writeTime=0;
            for(uint8_t page=0;page<(mode.pages?8:1);++page) {
                benchClock(mode.oledHz);const uint32_t started=micros();
                if(mode.pages)mono.updateDisplayArea(0,page,16,1);else mono.sendBuffer();
                writeTime+=micros()-started;
                if(mode.pages)benchPoll(mode.sensorHz,origin);
                if(oledErrors!=errorStart)break;
            }
            const uint32_t span=micros()-frameStart;
            bench.writeSum+=writeTime;bench.maxWrite=max(bench.maxWrite,writeTime);
            bench.spanSum+=span;bench.maxSpan=max(bench.maxSpan,span);bench.minSpan=min(bench.minSpan,span);
            if(oledErrors==errorStart)++bench.frames;
            if(mode.fps)nextFrame=now+1000000u/mode.fps;
        }
        if(sensorErrors-sensorBefore+oledErrors-oledBefore+bench.clockErrors+bench.identityErrors>8) {aborted=true;break;}
        yield();
    }
    const uint32_t elapsed=micros()-origin;
    if(mode.sensorHz)benchIdentity(mode.sensorHz);
    Serial.printf("{\"type\":\"result\",\"case\":\"%s\",\"oled_hz\":%lu,\"sensor_bus_hz\":%lu,\"pages\":%s,\"target_fps\":%u,\"elapsed_us\":%lu,\"frames\":%lu,\"fps\":%.3f,\"mean_write_us\":%.3f,\"max_write_us\":%lu,\"mean_span_us\":%.3f,\"max_span_us\":%lu,\"samples\":%lu,\"sample_hz\":%.3f,\"max_gap_us\":%lu,\"gaps_over_30ms\":%lu,\"gaps_over_40ms\":%lu,\"status_reads\":%lu,\"sensor_errors\":%lu,\"oled_errors\":%lu,\"identity_errors\":%lu,\"clock_errors\":%lu,\"clock_switches\":%lu,\"same_raw\":%lu,\"max_same_run\":%lu,\"alignment_errors\":%lu,\"trace_dropped\":%lu,\"aborted\":%s}\n",
        mode.name,(unsigned long)mode.oledHz,(unsigned long)mode.sensorHz,mode.pages?"true":"false",mode.fps,
        (unsigned long)elapsed,(unsigned long)bench.frames,bench.frames*1000000.0/elapsed,
        bench.frames?double(bench.writeSum)/bench.frames:0,(unsigned long)bench.maxWrite,
        bench.frames?double(bench.spanSum)/bench.frames:0,(unsigned long)bench.maxSpan,(unsigned long)bench.reads,
        bench.reads>1?(bench.reads-1)*1000000.0/(bench.lastSample-bench.firstSample):0,
        (unsigned long)bench.maxGap,(unsigned long)bench.over30,(unsigned long)bench.over40,(unsigned long)bench.status,
        (unsigned long)(sensorErrors-sensorBefore),(unsigned long)(oledErrors-oledBefore),
        (unsigned long)bench.identityErrors,(unsigned long)bench.clockErrors,(unsigned long)bench.clockSwitches,
        (unsigned long)bench.sameRaw,(unsigned long)bench.maxSameRun,(unsigned long)bench.rawAlignmentErrors,
        (unsigned long)bench.traceDropped,aborted?"true":"false");
    Serial.printf("{\"type\":\"trace\",\"case\":\"%s\",\"samples\":[",mode.name);
    for(uint32_t i=0;i<bench.traceCount;++i) {
        const auto& t=benchTrace[i];
        Serial.printf("%s[%lu,%d,%d,%d]",i?",":"",(unsigned long)t.us,t.raw[0],t.raw[1],t.raw[2]);
    }
    Serial.println("]}");Serial.flush();benchClock(400000);
}
void runSuite(bool reverse,bool longCheck=false) {
    screen=nullptr;benchClock(400000);Wire.setTimeOut(5);
    sensorReady=initSensor();startDisplay('1');
    if(!sensorReady||!screen) {Serial.println("BENCH_FAILED,initialization");return;}
    if(longCheck)runBench(benchModes[10],30);
    else for(unsigned i=0;i<sizeof(benchModes)/sizeof(benchModes[0]);++i) {
        const unsigned j=reverse?sizeof(benchModes)/sizeof(benchModes[0])-1-i:i;
        runBench(benchModes[j],8);
    }
    benchClock(400000);Wire.setTimeOut(30);screen=nullptr;
    Serial.println("BENCH_SUITE_DONE");
}
}
void setup() {
    Serial.begin(115200); Serial.setTxTimeoutMs(50);
    Wire.setBufferSize(256);
    Wire.begin(kSdaPin, kSclPin, kI2cHz); Wire.setTimeOut(30);
    delay(300);
    scan(); sensorReady = initSensor(); help();
}
void loop() {
    if (Serial.available()) {
        char c = Serial.read();
        if (c == 's') { screen = nullptr; scan(); }
        else if (c == 'i') sensorReady = initSensor();
        else if (c == '1' || c == '2') startDisplay(c);
        else if (c == '0') screen = nullptr;
        else if (c == '?') help();
        else if (c == 'b'||c=='B'||c=='T')runSuite(c=='B',c=='T');
    }
    pollSensor();
    uint32_t now = millis();
    if (screen && now - lastFrame >= 1000) { lastFrame = now; draw(); }
    if (now - lastReport >= 1000) {
        lastReport = now;
        Serial.printf("STAT,ms=%lu,ready=%d,samples=%lu,age_ms=%lu,max_gap_ms=%lu,XYZ=%.3f/%.3f/%.3f,sensor_errors=%lu,oled_errors=%lu,frames=%lu\n",
            (unsigned long)now, sensorReady, (unsigned long)samples,
            (unsigned long)(haveSample ? now-lastSample : UINT32_MAX), (unsigned long)maxGap,
            xyz[0], xyz[1], xyz[2], (unsigned long)sensorErrors, (unsigned long)oledErrors, (unsigned long)frames);
    }
    delay(1);
}
