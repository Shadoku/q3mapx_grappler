// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>
#include <vector>

namespace q3mapx {
// A float as an IEEE 754 half, rounded to the nearest (ties to even); values above the largest
// half (65504) are held at it, negative values and NaN become 0.
uint16_t floatToHalf( float value );
// An OpenEXR 2 file, single part, scan lines in increasing Y, channels B, G, R of HALF, data and
// display window 0..width-1 by 0..height-1: rgb holds width * height R, G, B floats, the first row
// first. zip selects ZIP compression (16 lines a block), else NONE. See docs/GRAPPLE-PROFILE.md.
std::vector<uint8_t> encodeEXR( const float* rgb, int width, int height, bool zip = true );
} // namespace q3mapx
