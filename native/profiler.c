// SPDX-License-Identifier: GPL-2.0-or-later
// A sampling profiler for the CPU-bound areas: every 10 ms the program counter of each running
// thread is recorded. Every 10 s of heavy load, the most frequent ones are printed as offsets
// into the app's two images (resolved off the device with their symbol tables) and as system
// symbol names. Nothing of the game's data or memory is read.
#include "profiler.h"
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach/mach.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

enum { Slots = 1 << 16, Ticks = 1000, Reports = 40, MaxImages = 1024 };
enum { ImageRecomp, ImageApp, ImageSystem, Images };
enum { Main, Gpu, GxWorker, Recorder, Fmod, Other, Kinds };
typedef struct { uint64_t pc; uint32_t count; uint32_t caller; } Slot;
typedef struct { uint64_t base, end; int kind; } Range;

static Slot slots[Slots], sorted[Slots];
static Range ranges[MaxImages];
static int range_count;
static uint32_t used, samples, matrix[Kinds][Images];

static void load_ranges(void) {
    range_count = 0;
    for (uint32_t i = 0; i < _dyld_image_count() && range_count < MaxImages; ++i) {
        const struct mach_header_64 *h = (const struct mach_header_64 *)_dyld_get_image_header(i);
        const char *name = _dyld_get_image_name(i);
        if (!h || !name || h->magic != MH_MAGIC_64) continue;
        const struct load_command *c = (const struct load_command *)(h + 1);
        for (uint32_t n = 0; n < h->ncmds; ++n) {
            const struct segment_command_64 *s = (const struct segment_command_64 *)c;
            if (c->cmd == LC_SEGMENT_64 && !strcmp(s->segname, SEG_TEXT)) {
                const char *leaf = strrchr(name, '/');
                leaf = leaf ? leaf + 1 : name;
                const int kind = !strcmp(leaf, "librecomp.dylib") ? ImageRecomp
                                 : !strncmp(leaf, "BloodborneIOS", 13) ? ImageApp : ImageSystem;
                ranges[range_count++] = (Range){(uint64_t)h, (uint64_t)h + s->vmsize, kind};
                break;
            }
            c = (const struct load_command *)((const char *)c + c->cmdsize);
        }
    }
}

static const Range *find_range(uint64_t pc) {
    for (int i = 0; i < range_count; ++i)
        if (pc >= ranges[i].base && pc < ranges[i].end) return &ranges[i];
    return NULL;
}

static void add(uint64_t pc, uint32_t caller) {
    uint64_t i = ((pc ^ caller) * 0x9e3779b97f4a7c15ull) >> 48;
    for (;; i = (i + 1) & (Slots - 1)) {
        if (slots[i].pc == pc && slots[i].caller == caller) { ++slots[i].count; return; }
        if (!slots[i].pc) {
            if (used >= Slots * 3 / 4) return;
            ++used;
            slots[i] = (Slot){pc, 1, caller};
            return;
        }
    }
}

static int thread_kind(const char *name) {
    if (!name[0]) return Main; // the guest's main thread has no name
    if (!strncmp(name, "shadPS4:GpuComm", 15)) return Gpu;
    if (!strncmp(name, "GXWorker", 8)) return GxWorker;
    if (!strncmp(name, "bb:VkRecorder", 13)) return Recorder;
    if (!strncmp(name, "FMOD", 4)) return Fmod;
    return Other;
}

static void sample(thread_t self) {
    thread_act_array_t threads;
    mach_msg_type_number_t count;
    if (task_threads(mach_task_self(), &threads, &count) != KERN_SUCCESS) return;
    for (mach_msg_type_number_t t = 0; t < count; ++t) {
        thread_extended_info_data_t info;
        mach_msg_type_number_t size = THREAD_EXTENDED_INFO_COUNT;
        arm_thread_state64_t state;
        mach_msg_type_number_t state_size = ARM_THREAD_STATE64_COUNT;
        if (threads[t] != self &&
            thread_info(threads[t], THREAD_EXTENDED_INFO, (thread_info_t)&info, &size) == KERN_SUCCESS &&
            info.pth_run_state == TH_STATE_RUNNING &&
            thread_get_state(threads[t], ARM_THREAD_STATE64, (thread_state_t)&state, &state_size) ==
                KERN_SUCCESS) {
            const uint64_t mask = 0x0000007fffffffffull;
            const uint64_t pc = (uint64_t)arm_thread_state64_get_pc(state) & mask;
            const Range *r = find_range(pc);
            const int image = r ? r->kind : ImageSystem;
            ++matrix[thread_kind(info.pth_name)][image];
            ++samples;
            add(pc, 0);
            if (image == ImageSystem) { // who called into the system library
                const uint64_t lr = (uint64_t)arm_thread_state64_get_lr(state) & mask;
                const Range *from = find_range(lr);
                if (from && from->kind != ImageSystem)
                    add(lr - from->base, from->kind == ImageRecomp ? 1 : 2);
            }
        }
        mach_port_deallocate(mach_task_self(), threads[t]);
    }
    vm_deallocate(mach_task_self(), (vm_address_t)threads, count * sizeof(*threads));
}

static int by_count(const void *a, const void *b) {
    const uint32_t x = ((const Slot *)a)->count, y = ((const Slot *)b)->count;
    return x < y ? 1 : x > y ? -1 : 0;
}

/* Prints "Profile <label>: offset count ..." for the most frequent entries `pick` accepts. */
static void print_offsets(const char *label, int wanted_image, uint32_t wanted_caller, int limit) {
    int printed = 0;
    for (uint32_t i = 0; i < used && printed < limit; ++i) {
        const Slot *s = &sorted[i];
        if (s->caller != wanted_caller) continue;
        uint64_t offset = s->pc;
        if (!wanted_caller) {
            const Range *r = find_range(s->pc);
            if (!r || r->kind != wanted_image) continue;
            offset = s->pc - r->base;
        }
        if (printed % 10 == 0) printf("%sProfile %s:", printed ? "\n" : "", label);
        printf(" %llx %u", (unsigned long long)offset, s->count);
        ++printed;
    }
    if (printed) printf("\n");
}

static void print_system(void) {
    static struct { char name[64]; uint32_t count; } names[400];
    int used_names = 0, looked = 0;
    for (uint32_t i = 0; i < used && looked < 400; ++i) {
        const Slot *s = &sorted[i];
        if (s->caller) continue;
        const Range *r = find_range(s->pc);
        if (r && r->kind != ImageSystem) continue;
        ++looked;
        Dl_info info;
        const char *name = dladdr((const void *)s->pc, &info) && info.dli_sname ? info.dli_sname : "?";
        int n = 0;
        while (n < used_names && strncmp(names[n].name, name, sizeof(names[n].name) - 1)) ++n;
        if (n == used_names) {
            snprintf(names[n].name, sizeof(names[n].name), "%s", name);
            names[n].count = 0;
            ++used_names;
        }
        names[n].count += s->count;
    }
    for (int shown = 0; shown < 30; ++shown) {
        int best = -1;
        for (int n = 0; n < used_names; ++n)
            if (names[n].count && (best < 0 || names[n].count > names[best].count)) best = n;
        if (best < 0) break;
        printf("Profile system: %s %u\n", names[best].name, names[best].count);
        names[best].count = 0;
    }
}

static void report(uint32_t number) {
    static const char *const kinds[Kinds] = {"main", "gpu", "gxworker", "recorder", "fmod", "other"};
    printf("Profile report %u: %u running samples in %d ticks; per thread kind as game code/app/system:",
           number, samples, Ticks);
    for (int k = 0; k < Kinds; ++k)
        printf(" %s %u/%u/%u", kinds[k], matrix[k][ImageRecomp], matrix[k][ImageApp],
               matrix[k][ImageSystem]);
    printf("\n");
    uint32_t n = 0;
    for (uint32_t i = 0; i < Slots; ++i)
        if (slots[i].pc) sorted[n++] = slots[i];
    qsort(sorted, n, sizeof(*sorted), by_count);
    print_offsets("game", ImageRecomp, 0, 300);
    print_offsets("app", ImageApp, 0, 200);
    print_offsets("system-from-game", 0, 1, 40);
    print_offsets("system-from-app", 0, 2, 80);
    print_system();
    fflush(stdout);
}

static void *run(void *unused) {
    (void)unused;
    pthread_setname_np("bb:Profiler");
    const thread_t self = mach_thread_self();
    uint32_t reports = 0, ticks = 0;
    load_ranges();
    while (reports < Reports) {
        usleep(10000);
        sample(self);
        if (++ticks < Ticks) continue;
        if (samples >= 2 * Ticks) report(++reports); // only loaded intervals
        ticks = samples = used = 0;
        memset(slots, 0, sizeof(slots));
        memset(matrix, 0, sizeof(matrix));
        load_ranges(); // the game code library is loaded after start
    }
    mach_port_deallocate(mach_task_self(), self);
    return NULL;
}

void bb_ios_profiler_start(void) {
    pthread_t thread;
    if (!pthread_create(&thread, NULL, run, NULL)) pthread_detach(thread);
}
