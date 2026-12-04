#pragma once
#include <Lifecycle.h>

namespace fliptick {
// Development-only logical events, not a sensor classifier.
class ConsoleInput {
public:
    InputFrame poll();
    bool takeClockDemo() { const bool value = clockDemo_; clockDemo_ = false; return value; }
    bool takeClockClear() { const bool value = clockClear_; clockClear_ = false; return value; }
private:
    bool clockDemo_ = false;
    bool clockClear_ = false;
    bool connected_ = false;
};
}
