#pragma once
#include <Lifecycle.h>

namespace fliptick {
// Development-only logical events, not a sensor classifier.
class ConsoleInput {
public:
    InputFrame poll();
private:
    bool connected_ = false;
};
}
