/* Stand-in for the recompiled library: a hit push_back and a caller that calls it directly, as
 * recompiled callers do. Written for this test; no game code. */
#include "recomp/rc.h"
#include <stdlib.h>
#include <string.h>

static RcFn push_direct;
static int getenv_observe;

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

/* What a caller could see after each push_back: the registers and the array. rdi points into the
 * scratch array past the cap (an address that differs from build to build): what it points at is
 * folded in instead of the address. */
uint64_t fixture_seen = 0xcbf29ce484222325ull;
static void mix(uint64_t v) { fixture_seen = (fixture_seen ^ v) * 0x100000001b3ull; }

static void observe(const BbCpu *c, uint64_t array, uint64_t hit) {
    for (int i = 0; i < 16; ++i) { /* addresses differ from run to run: by name */
        if (i == 7 || i == 4 || i == 5) continue;
        mix(c->r[i] == array ? 1 : c->r[i] == hit ? 2 : c->r[i]);
    }
    mix(c->rip);
    const uint8_t *a = (const uint8_t *)(uintptr_t)c->r[7];
    mix(c->r[7] == array);
    int32_t size, capacity;
    memcpy(&size, a + 0x28, 4);
    memcpy(&capacity, a + 0x2c, 4);
    mix((uint32_t)size);
    mix((uint32_t)capacity);
    if (c->r[7] != array) { /* the scratch array: the hit it received */
        const uint8_t *data;
        uint64_t word;
        memcpy(&data, a + 0x20, 8);
        for (int i = 0; i < 12; ++i) { memcpy(&word, data + i * 8, 8); mix(word); }
    }
}

static void driver(BbCpu *c) { /* rdi: array, rsi: hit, rdx: calls */
    const uint64_t array = c->r[7], hit = c->r[6], calls = c->r[2];
    for (uint64_t i = 0; i < calls; ++i) {
        c->r[7] = array;
        c->r[6] = hit;
        c->r[4] -= 8;
        bb_store(c->r[4], 8, 0x1234);
        push_direct(c);
        if (getenv_observe) observe(c, array, hit);
        ++*(float *)(uintptr_t)hit; /* every hit differs */
    }
    ret(c);
}

const RcFunction *bb_recomp_init(const RcApi *api, size_t *count) {
    (void)api;
    getenv_observe = getenv("FIXTURE_OBSERVE") != NULL;
    static RcFunction f[2];
    f[0] = (RcFunction){0x100, 10, strtoull(getenv("FIXTURE_PUSH_HASH"), 0, 16), push_back, &push_direct};
    f[1] = (RcFunction){0x200, 1, strtoull(getenv("FIXTURE_DRIVER_HASH"), 0, 16), driver, 0};
    *count = 2;
    return f;
}
