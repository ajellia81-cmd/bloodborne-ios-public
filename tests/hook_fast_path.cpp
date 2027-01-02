// Runs the real hook installer, the real hit collector hook (cut from the patched runtime into
// hit_hook.inc) and the real recompiled dispatch, with the full register snapshot or with the
// integer-only path, and prints what the guest saw. Both must match.
#include "bbport_guest_code_hooks.h"
#include "cpu/bbcpu.h"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <vector>

extern "C" {
std::uint64_t bb_image_base;
void* runtime_low_map(size_t size, int prot) {
    void* p = mmap(nullptr, size, prot, MAP_PRIVATE | MAP_ANON, -1, 0);
    return p == MAP_FAILED ? nullptr : p;
}
#ifdef __APPLE__
void* bb_low_map(size_t size, int prot) { return runtime_low_map(size, prot); }
#endif
void bbcpu_recomp_load(std::uint64_t image_base);
std::uint64_t bbcpu_recomp_hash(std::uint64_t start, std::uint64_t size);
#ifndef FIXTURE_UPSTREAM
void bbcpu_set_gpr_hook(std::uint64_t entry, void (*fn)(std::uint64_t*));
#endif
}
#include <dlfcn.h>

using u8 = std::uint8_t;
using u64 = std::uint64_t;
#define ImageBase bb_image_base
std::atomic<u64> hits_dropped{0};
// The patched runtime's hook, or (FIXTURE_UPSTREAM) the upstream one it must behave like.
#ifndef FIXTURE_UPSTREAM
#include "bb_nan_probe.h"
#endif
#include "hit_hook.inc"

int main(int argc, char** argv) {
    const bool fast = argc > 2 && std::strcmp(argv[2], "fast") == 0;
    const u64 calls = argc > 3 ? std::strtoull(argv[3], nullptr, 10) : 1000000;
    setenv("BB_CPU", "interp", 1);
    setenv("BB_RECOMP_LIB", argv[1], 1);
#ifdef __APPLE__
    const int prot = PROT_READ | PROT_WRITE;
#else
    const int prot = PROT_READ | PROT_WRITE | PROT_EXEC;
#endif
    auto* image = static_cast<u8*>(mmap(nullptr, 1 << 16, prot, MAP_PRIVATE | MAP_ANON, -1, 0));
    bb_image_base = reinterpret_cast<u64>(image);
    const std::array<u8, 10> push = {0x55, 0x48, 0x89, 0xe5, 0x41, 0x56, 0x41, 0x5e, 0x5d, 0xc3};
    std::memcpy(image + 0x100, push.data(), push.size());
    image[0x200] = 0xc3;
    bbcpu_add_guest_code(bb_image_base, 1 << 16);
    char hex[32];
    std::snprintf(hex, sizeof(hex), "%llx", (unsigned long long)bbcpu_recomp_hash(bb_image_base + 0x100, 10));
    setenv("FIXTURE_PUSH_HASH", hex, 1);
    std::snprintf(hex, sizeof(hex), "%llx", (unsigned long long)bbcpu_recomp_hash(bb_image_base + 0x200, 1));
    setenv("FIXTURE_DRIVER_HASH", hex, 1);
    if (!Core::InstallGuestCodeHook(image + 0x100, std::span<const u8>(push.data(), 6), 0, HitPushBackHook)) {
        return 2;
    }
#ifdef FIXTURE_UPSTREAM
    if (fast) return 2;
#else
    if (fast) bbcpu_set_gpr_hook(bb_image_base + 0x100, HitPushBackGpr);
#endif
    bbcpu_recomp_load(bb_image_base);

    alignas(16) static u8 array[0x30];
    alignas(16) static float hit[24] = {};
    std::vector<u8> data(70000 * 96);
    void* d = data.data();
    const std::int32_t capacity = 70000;
    std::memcpy(array + 0x20, &d, 8);
    std::memcpy(array + 0x2c, &capacity, 4);
    const u64 args[3] = {reinterpret_cast<u64>(array), reinterpret_cast<u64>(hit), calls};
    const auto begin = std::chrono::steady_clock::now();
    // Repeated small collections below the cap, then one that runs past it.
    const char* mode = std::getenv("FIXTURE_MODE");
    if (mode && mode[0] == 'b') { // below the cap: the ordinary case, timed
        for (u64 done = 0; done < calls; done += 1000) {
            std::memset(array + 0x28, 0, 4);
            const u64 some[3] = {args[0], args[1], 1000};
            bbcpu_call(bb_image_base + 0x200, 3, some);
        }
    } else if (mode && mode[0] == 'r') { // collections around the cap, one after another
        for (const u64 n : {65535u, 65536u, 65537u, 70000u, 10u, 140000u, 1u, 66000u}) {
            std::memset(array + 0x28, 0, 4);
            const u64 some[3] = {args[0], args[1], n};
            bbcpu_call(bb_image_base + 0x200, 3, some);
        }
    } else {
        bbcpu_call(bb_image_base + 0x200, 3, args);
    }
    const double ns = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - begin).count();
    std::int32_t size = 0;
    std::memcpy(&size, array + 0x28, 4);
    u64 sum = 0xcbf29ce484222325ull;
    for (u8 b : data) sum = (sum ^ b) * 0x100000001b3ull;
    const auto* seen = static_cast<const std::uint64_t*>(
        dlsym(dlopen(argv[1], RTLD_NOW | RTLD_NOLOAD), "fixture_seen"));
    std::printf("result size=%d data=%llx last=%g seen=%llx\n", size, (unsigned long long)sum, hit[0],
                (unsigned long long)*seen);
    // Bookkeeping only: the patched hook counts drops in batches.
    std::printf("dropped=%llu\n", (unsigned long long)hits_dropped.load());
    std::printf("time %s %.1f ns/call\n", fast ? "fast" : "full", ns / double(calls));
}
