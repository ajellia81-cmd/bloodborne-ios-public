// SPDX-License-Identifier: GPL-2.0-or-later
// Dynamic scene resolution for a 30 FPS game: decides the linear size of the raster proxies
// from the GPU time of a frame. Pure logic (tests/dynres.cpp). Modeled on the Bayonetta 3
// port's controller: short windows, quick steps down, slow steps up, quiet time after a step.
// Added here: a step down that does not buy GPU time is undone, so quality is not lost for
// nothing when the load is in passes that do not scale (compute, shadow maps).
#pragma once
#include <cstdio>

struct BbDynRes {
    // 70 % of 1434x660 is the floor: MetalFX scales by at most 3 (2868 / 1004 = 2.86).
    static constexpr int Levels = 4;
    static constexpr int Percent[Levels] = {100, 90, 80, 70};
    static constexpr int Window = 10;           // frames
    static constexpr double DownMs = 31.0;      // two windows above: one level
    static constexpr double NowMs = 34.5;       // one window above: at once
    static constexpr double LateMs = 39.0;      // two windows above: two levels
    static constexpr double UpMs = 28.5;        // predicted time the higher level must fit in
    static constexpr double LoadMs = 60.0;      // loading and stalls: ignored
    static constexpr int UpWindows = 30;        // 10 s at 30 FPS
    static constexpr int FirstBackoff = 90;     // windows (30 s) after a step that did not help

    int level = 0;
    double window_ms = 0; // of the last full window (for logs)

    // `busy` is the total GPU busy time in seconds so far. Called once per frame.
    int Tick(double busy) {
        if (frames == 0) start = busy;
        if (++frames <= Window) return Percent[level];
        const double ms = (busy - start) * 1000.0 / Window;
        start = busy;
        frames = 1;
        window_ms = ms;
        if (locked > 0) --locked;
        if (ms <= 0) return Percent[level];
        if (ms > LoadMs) {
            high = late = low = 0;
            probing = 0;
            return Percent[level];
        }
        if (quiet > 0) {
            --quiet;
            return Percent[level];
        }
        if (probing > 0) {
            probe_sum += ms;
            if (--probing == 0) {
                const double after = probe_sum / ProbeWindows;
                if (after > before * 0.94) {
                    std::printf("Dynamic resolution: %d%% gave no gain (GPU %.1f -> %.1f ms); back to "
                                "%d%% for %d s\n", Percent[level], before, after, Percent[from],
                                backoff * Window / 30);
                    level = from;
                    locked = backoff;
                    if (backoff < 900) backoff *= 2;
                    quiet = 2;
                } else {
                    backoff = FirstBackoff;
                }
                high = late = low = 0;
            }
            return Percent[level];
        }
        high = ms > DownMs ? high + 1 : 0;
        late = ms > LateMs ? late + 1 : 0;
        if (level + 1 < Levels && locked == 0 && (ms > NowMs || high >= 2)) {
            from = level;
            level += late >= 2 && level + 2 < Levels ? 2 : 1;
            before = high >= 2 ? (ms + previous) / 2 : ms;
            probing = ProbeWindows;
            probe_sum = 0;
            quiet = 2;
            high = late = low = 0;
            std::printf("Dynamic resolution: GPU %.1f ms a frame, scene raster at %d%%\n", ms,
                        Percent[level]);
        } else if (level > 0) {
            const double ratio = double(Percent[level - 1]) / Percent[level];
            low = ms * (0.5 + 0.5 * ratio * ratio) < UpMs ? low + 1 : 0;
            if (low >= UpWindows) {
                --level;
                quiet = 12;
                low = 0;
                std::printf("Dynamic resolution: GPU %.1f ms a frame, scene raster back to %d%%\n",
                            ms, Percent[level]);
            }
        }
        previous = ms;
        return Percent[level];
    }

private:
    static constexpr int ProbeWindows = 3;
    int frames = 0, high = 0, late = 0, low = 0, quiet = 0, locked = 0, probing = 0, from = 0;
    int backoff = FirstBackoff;
    double start = 0, previous = 0, before = 0, probe_sum = 0;
};
