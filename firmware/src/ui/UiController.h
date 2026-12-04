#pragma once
#include "UiBackend.h"

namespace fliptick {
class UiController {
public:
    explicit UiController(UiBackend& backend) : backend_(backend) {}
    void begin();
    void update(TimeMs now, const Snapshot& snapshot, const ClockReading& clock);
private:
    static Page pageFor(const Snapshot& snapshot);

    UiBackend& backend_;
    bool initialized_ = false;
    bool powered_ = false;
    Page page_ = Page::Clock;
    uint32_t revision_ = 0;
    DisplayRotation rotation_ = DisplayRotation::Landscape;
    TimeMs lastModelAt_ = 0;
};
}
