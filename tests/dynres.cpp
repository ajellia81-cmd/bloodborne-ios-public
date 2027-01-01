// SPDX-License-Identifier: GPL-2.0-or-later
// Synthetic GPU loads for native/dynres.h.
#include "../native/dynres.h"
#include <cassert>

static int Run(BbDynRes& d, double& busy, int frames, double full_ms, double scalable) {
    int percent = BbDynRes::Percent[d.level];
    for (int i = 0; i < frames; ++i) {
        const double p = percent / 100.0;
        busy += full_ms * (1 - scalable + scalable * p * p) / 1000.0;
        percent = d.Tick(busy);
    }
    return percent;
}
int main() {
    { // a light scene is never touched
        BbDynRes d;
        double busy = 0;
        assert(Run(d, busy, 3000, 20.0, 0.7) == 100);
    }
    { // raster-bound: steps down until it fits, then recovers in a light scene
        BbDynRes d;
        double busy = 0;
        const int low = Run(d, busy, 900, 36.0, 0.7);
        assert(low < 100 && low >= 70);
        assert(36.0 * (0.3 + 0.7 * low * low / 10000.0) < 31.5);
        assert(Run(d, busy, 3000, 10.0, 0.7) == 100);
    }
    { // nothing scales: the step is undone
        BbDynRes d;
        double busy = 0;
        assert(Run(d, busy, 120, 33.0, 0.0) == 100);
        int reduced = 0;
        for (int i = 0; i < 9000; ++i) reduced += Run(d, busy, 1, 33.0, 0.0) != 100;
        assert(reduced < 9000 / 10);
    }
    { // loading spikes do not lower the resolution
        BbDynRes d;
        double busy = 0;
        assert(Run(d, busy, 600, 200.0, 0.7) == 100);
    }
    std::puts("dynres: ok");
}
