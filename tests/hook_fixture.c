/* Stand-in for the recompiled library: a hit push_back and a caller that calls it directly, as
 * recompiled callers do. Written for this test; no game code. */
#include "recomp/rc.h"
#include <stdlib.h>
#include <string.h>

static RcFn push_direct;

static void ret(BbCpu *c) { c->rip = bb_load(c->r[4], 8); c->r[4] += 8; }

static void push_back(BbCpu *c) { /* rdi: array {data +0x20, size +0x28, capacity +0x2c}, rsi: hit */
    uint8_t *a = (uint8_t *)(uintptr_t)c->r[7];
    uint8_t *data;
    int32_t size, capacity;
    memcpy(&data, a + 0x20, 8);
    memcpy(&size, a + 0x28, 4);
    memcpy(&capacity, a + 0x2c, 4);
    if (size < capacity) {
        memcpy(data + (size_t)size * 96, (const void *)(uintptr_t)c->r[6], 96);
        ++size;
        memcpy(a + 0x28, &size, 4);
    }
    ret(c);
}

static void driver(BbCpu *c) { /* rdi: array, rsi: hit, rdx: calls */
    const uint64_t array = c->r[7], hit = c->r[6], calls = c->r[2];
    for (uint64_t i = 0; i < calls; ++i) {
        c->r[7] = array;
        c->r[6] = hit;
        c->r[4] -= 8;
        bb_store(c->r[4], 8, 0x1234);
        push_direct(c);
        ++*(float *)(uintptr_t)hit; /* every hit differs */
    }
    ret(c);
}

const RcFunction *bb_recomp_init(const RcApi *api, size_t *count) {
    (void)api;
    static RcFunction f[2];
    f[0] = (RcFunction){0x100, 10, strtoull(getenv("FIXTURE_PUSH_HASH"), 0, 16), push_back, &push_direct};
    f[1] = (RcFunction){0x200, 1, strtoull(getenv("FIXTURE_DRIVER_HASH"), 0, 16), driver, 0};
    *count = 2;
    return f;
}
