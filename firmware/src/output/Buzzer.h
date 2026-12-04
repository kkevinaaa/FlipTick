#pragma once
#include <Lifecycle.h>

namespace fliptick {
class Buzzer {
public:
    void begin();
    void update(const Snapshot& snapshot);
    bool available() const { return available_; }
private:
    bool available_ = false;
    bool on_ = false;
};
}
