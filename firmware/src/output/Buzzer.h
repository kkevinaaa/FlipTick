#pragma once
#include <Lifecycle.h>

namespace fliptick {
class Buzzer {
public:
    void begin();
    void update(const Snapshot& snapshot, uint8_t volume);
    bool available() const { return available_; }
    bool on() const { return on_; }
    uint8_t duty() const { return duty_; }
    uint32_t pulses() const { return pulses_; }
private:
    bool available_ = false;
    bool on_ = false;
    uint8_t duty_ = 0;
    uint32_t pulses_ = 0;
};
}
