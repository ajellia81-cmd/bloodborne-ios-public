// SPDX-License-Identifier: GPL-2.0-or-later
#include <metal_stdlib>
using namespace metal;

kernel void port_probe(device uint* output [[buffer(0)]],
                       uint index [[thread_position_in_grid]]) {
    output[index] = index + 7;
}
