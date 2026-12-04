#pragma once
namespace fliptick { namespace motionCalibration {
// Current module: six-face record 20261201_224944_6797c87d.
constexpr const char* kSource = "20261201_224944_6797c87d";
constexpr float kBias[3] = {-.01171875f, .126953125f, .138671875f};
constexpr float kScale[3] = {1.f, .994140625f, .994140625f};
inline float correct(float g, int axis) { return (g-kBias[axis])/kScale[axis]; }
} }
