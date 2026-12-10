#pragma once
#include <stdint.h>

namespace fliptick {
// Each dot is exactly 2x2 pixels. The same local order is used in either
// direction, so a disappearing dot retraces the appearing dot's steps.
namespace colonPixels {
constexpr int dx[4]={0,1,1,0};
constexpr int dy[4]={0,0,1,1};
inline int upperOffset(bool compact) { return compact?11:17; }
inline int lowerOffset(bool compact) { return compact?3:5; }
}
}
