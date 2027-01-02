// The hit collector hook of the patched runtime, copied into bbport_guest_hooks.cpp in place of
// the earlier body (scripts/patch-ios-formats-performance.py). What the guest sees is the
// upstream fix unchanged: past the cap rdi points at a scratch array and the game's push_back
// runs as it is. Only the bookkeeping per dropped hit is cheaper: one thread-local block, and
// the clock, the shared counter and the report once every 256 drops.
struct alignas(16) ScratchArray {
    u8 head[0x20];
    void* data;
    std::int32_t size;
    std::int32_t capacity;
};
struct HitCollectorState {
    alignas(16) std::array<u8, 96> hit{};
    ScratchArray scratch{};
    std::uint32_t until_sample = 0, unflushed = 0;
    std::chrono::steady_clock::time_point begin{}, capped{}, dropped_at{}, last{}, baseline_at{};
    u64 collections = 0, reported_collections = 0, overflowed = 0;
    double fill_ms = 0, over_ms = 0, after_ms = 0;
    bool over = false;
};
constexpr std::uint32_t HitSample = 256;
/// The caller of the hit query wrapper seen in every overflowing collection.
constexpr u64 HitQueryReturn = 0xb5c66a;

__attribute__((noinline)) void HitCollectorBegin(HitCollectorState& t, u64 rbp, u64 rsp) {
    const auto now = std::chrono::steady_clock::now();
    if (t.over) { // the collection that overflowed is done
        t.over = false;
        ++t.overflowed;
        t.fill_ms += std::chrono::duration<double, std::milli>(t.capped - t.begin).count();
        t.over_ms += std::chrono::duration<double, std::milli>(t.dropped_at - t.capped).count();
        t.after_ms += std::chrono::duration<double, std::milli>(now - t.dropped_at).count();
    }
    t.begin = now;
    t.until_sample = 0;
    // A few ordinary queries by the same route, to compare the overflowing ones against.
    static std::atomic<int> baselines{0};
    if (++t.collections % 64 == 0 && baselines.load(std::memory_order_relaxed) < 12 &&
        now - t.baseline_at >= std::chrono::seconds(5) &&
        BbNanProbe::Through(HitQueryReturn, ImageBase, rbp, rsp)) {
        t.baseline_at = now;
        BbNanProbe::Report("normal", baselines.fetch_add(1, std::memory_order_relaxed), ImageBase,
                           rbp, rsp);
    }
}

/// Every HitSample-th dropped hit of a collection, starting with its first.
__attribute__((noinline)) void HitCollectorSample(HitCollectorState& t, std::int32_t size,
                                                  u64 rsi, u64 rbp, u64 rsp) {
    const auto now = std::chrono::steady_clock::now();
    t.dropped_at = now;
    const u64 total = hits_dropped.fetch_add(t.unflushed, std::memory_order_relaxed) + t.unflushed;
    t.unflushed = 0;
    static std::atomic<bool> announced{false};
    if (!announced.exchange(true, std::memory_order_relaxed)) {
        std::printf("Engine fixes: a hit collector reached %d hits: further hits dropped\n", int(size));
    }
    if (!t.over) {
        t.over = true;
        t.capped = now;
        static std::atomic<int> probes{0};
        if (probes.load(std::memory_order_relaxed) < 12) {
            BbNanProbe::Report("overflow", probes.fetch_add(1, std::memory_order_relaxed),
                               ImageBase, rbp, rsp);
        }
    }
    if (t.last != std::chrono::steady_clock::time_point{} && now - t.last < std::chrono::seconds(1)) {
        return;
    }
    t.last = now;
    float f[8] = {};
    if (rsi) std::memcpy(f, reinterpret_cast<const void*>(rsi), sizeof(f));
    char callers[256] = "";
    int used = 0;
    // The return address, then the rbp chain, never leaving 1 MiB of this stack.
    u64 frame = rbp, ret = *reinterpret_cast<const u64*>(rsp);
    for (int depth = 0; depth < 10; ++depth) {
        used += std::snprintf(callers + used, sizeof(callers) - used, " %llx",
                              static_cast<unsigned long long>(ret - ImageBase));
        if (used >= int(sizeof(callers)) - 20 || (frame & 7) || frame < rsp ||
            frame - rsp > 0x100000) break;
        const auto* words = reinterpret_cast<const u64*>(frame);
        ret = words[1];
        frame = words[0];
    }
    std::printf("Hit collector over the cap: %llu dropped in total; hit %g %g %g %g / %g %g "
                "%g %g; callers%s\n", static_cast<unsigned long long>(total), f[0], f[1], f[2],
                f[3], f[4], f[5], f[6], f[7], callers);
    std::printf("Hit collector timing: %llu collections since the last report, %llu of them "
                "overflowed: %.0f ms to the cap, %.0f ms past it, %.0f ms after; current one "
                "%.0f ms old\n",
                static_cast<unsigned long long>(t.collections - t.reported_collections),
                static_cast<unsigned long long>(t.overflowed), t.fill_ms, t.over_ms, t.after_ms,
                std::chrono::duration<double, std::milli>(now - t.begin).count());
    t.reported_collections = t.collections;
    t.overflowed = 0;
    t.fill_ms = t.over_ms = t.after_ms = 0;
}

void HitPushBackRegisters(u64& rdi, u64 rsi, u64 rbp, u64 rsp) {
    static const std::int32_t cap = [] {
        const char* env = std::getenv("BB_HIT_COLLECTOR_CAP");
        const long v = env ? std::strtol(env, nullptr, 10) : 65536;
        return std::int32_t(v > 0 ? v : 65536);
    }();
    const auto* array = reinterpret_cast<const u8*>(rdi);
    if (!array) {
        return;
    }
    std::int32_t size = 0;
    void* data = nullptr;
    std::memcpy(&size, array + 0x28, sizeof(size));
    std::memcpy(&data, array + 0x20, sizeof(data));
    const bool keep = size < cap && (data || size == 0);
    if (keep && size != 0) {
        return;
    }
    static thread_local HitCollectorState state;
    HitCollectorState& t = state;
    if (size == 0) {
        HitCollectorBegin(t, rbp, rsp);
        if (keep) return;
    }
    t.scratch.data = t.hit.data();
    t.scratch.size = 0;
    t.scratch.capacity = 1;
    rdi = reinterpret_cast<u64>(&t.scratch);
    ++t.unflushed;
    if (t.until_sample == 0) {
        t.until_sample = HitSample;
        HitCollectorSample(t, size, rsi, rbp, rsp);
    }
    --t.until_sample;
}

