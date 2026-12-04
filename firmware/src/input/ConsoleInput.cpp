#include "ConsoleInput.h"
#include <Arduino.h>

namespace fliptick {
InputFrame ConsoleInput::poll() {
    InputFrame input;
    // One byte per loop: queued commands cannot starve timers/animation.
    if (Serial.available() > 0) {
        const int command = Serial.read();
        if (command >= '1' && command <= '4') input.stableFace = FaceId(command - '0');
        switch (command) {
            case 'h': input.rotation = DisplayRotation::Landscape; break;
            case 'v': input.rotation = DisplayRotation::Portrait; break;
            case 'j': input.rotation = DisplayRotation::LandscapeReverse; break;
            case 'k': input.rotation = DisplayRotation::PortraitReverse; break;
            case 't': clockDemo_ = true; input.activity = true; break;
            case 'n': clockClear_ = true; input.activity = true; break;
            case 'u': input.stableFace = FaceId::ScreenUp; break;
            case 'd': input.stableFace = FaceId::ScreenDown; break;
            case 'w': input.activity = input.tap = true; break;
            case 's': input.shake = true; break;
            case 'z': input.settled = true; break;
            case 'a': input.settingsActivity = true; break;
            case 'c': connected_ = true; break;
            case 'x': connected_ = false; break;
            case 'e': input.closeSettings = true; connected_ = false; break;
            default: break;
        }
    }
    input.settingsConnected = connected_;
    return input;
}
}
