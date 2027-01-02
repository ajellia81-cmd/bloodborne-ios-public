#!/usr/bin/env python3
"""GPL-2.0-or-later: compatible upstream backports on the pinned API-4 runtime.
Sources: bloodborne-native/bloodborne-runtime commits named below.
Fail closed when patch context changes; never silently skip a backport.
"""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
runtime = root / "upstream-runtime"
for name in ("metal-single-region", "tess-state", "metal-encoder", "adaptive-time", "metal-playback", "raster-inputs", "compact-bindings", "slice-view-fast-path", "shared-kernel-pso", "kernel-flight-candidate", "render-state-reuse-candidate", "frame-phase-times", "buffer-lookup", "image-lookup"):
    patch = root / "scripts" / "backports" / (name + ".patch")
    subprocess.run(["git", "-C", str(runtime), "apply", "--check", str(patch)], check=True)
    subprocess.run(["git", "-C", str(runtime), "apply", str(patch)], check=True)
    print("Applied upstream backport", name, flush=True)

# Reuse existing timer starts to identify long waits without tracing every call.
scheduler = runtime / "gpu/shadps4/video_core/renderer_vulkan/vk_scheduler.cpp"
source = scheduler.read_text()
for wait, tail, label in (
    ("recorder_idle_cv.wait(lk, [this] { return RecordingIdle(); });", "lk.unlock();", "recording workers"),
    ("work_semaphore.Wait(tick);", "", "GPU timeline"),
):
    anchor = f"    {wait}\n}}"
    assert source.count(anchor) == 1, label
    source = source.replace(anchor, f"""    {wait}
    {tail}
    const auto waited = std::chrono::steady_clock::now() - timer.start;
    if (waited >= std::chrono::milliseconds(100)) {{
        static thread_local auto last_report = std::chrono::steady_clock::time_point{{}};
        const auto now = timer.start + waited;
        if (now - last_report >= std::chrono::seconds(1)) {{
            last_report = now;
            std::printf("iOS scheduler wait ({label}): %.2f ms\\n",
                        std::chrono::duration<double, std::milli>(waited).count());
        }}
    }}
}}""")
scheduler.write_text(source)

# Build 56: with fences honest and no draw pipe (fewer than 8 threads), the GPU command thread
# spent up to 44% of its time spinning until the recording thread reached the small guest copies
# queued behind all its Metal encoding (Build 55 "blocked: host copies"). Copy them at once on
# this thread instead, the path the runtime already takes when recording is direct.
buffer_cache = runtime / "gpu/shadps4/video_core/buffer_cache/buffer_cache.cpp"
source = buffer_cache.read_text()
old = "    if (!device.Recorder().DefersRecording()) {\n        // bbport: commands recorded on this thread"
assert source.count(old) == 1, "small guest copy"
source = source.replace(old, """    static const bool inline_copies = [] {
        const char* env = std::getenv("BB_SMALL_COPIES_INLINE");
        return env && env[0] == '1';
    }();
    if (inline_copies || !device.Recorder().DefersRecording()) {
        // bbport: commands recorded on this thread""")
buffer_cache.write_text(source)
print("iOS: small guest copies can run on the GPU command thread (BB_SMALL_COPIES_INLINE)")

# Build 58: the guest wait report hides waits of 5 ms and more, which are the ones that can hold a
# frame back. Show them, and enough rows that sleeping helper threads do not push others out.
kernel = runtime / "src/runtime_kernel.c"
source = kernel.read_text()
for old, new in (("i<n && i<12;++i) if (rows[i].ns/rows[i].count<5000000)", "i<n && i<40;++i)"),):
    assert source.count(old) == 1, "guest wait report"
    source = source.replace(old, new)
kernel.write_text(source)
print("iOS: the guest wait report includes long waits")

# Build 60: a long stutter on entering a wide area began right after "a hit collector reached 65536
# hits", with the main thread busy for 400 ms and more per frame. Report, at most once a second and
# only past the cap, how many hits are dropped, one hit's first floats and the guest callers.
hooks = runtime / "gpu/shim/bbport_guest_hooks.cpp"
source = hooks.read_text()
for old, new in (
    ("#include <atomic>\n", "#include <atomic>\n#include <chrono>\n"),
    ("    if (hits_dropped.fetch_add(1, std::memory_order_relaxed) == 0) {\n",
     """    const u64 total = hits_dropped.fetch_add(1, std::memory_order_relaxed) + 1;
    static thread_local u64 pending = 0;
    static thread_local std::chrono::steady_clock::time_point last{};
    if (pending++ % 1024 == 0) {
        const auto now = std::chrono::steady_clock::now();
        if (last == std::chrono::steady_clock::time_point{} || now - last >= std::chrono::seconds(1)) {
            last = now;
            float f[8] = {};
            if (r->rsi) std::memcpy(f, reinterpret_cast<const void*>(r->rsi), sizeof(f));
            char callers[256] = "";
            int used = 0;
            // The return address, then the rbp chain, never leaving 1 MiB of this stack.
            u64 frame = r->rbp, ret = *reinterpret_cast<const u64*>(r->rsp);
            for (int depth = 0; depth < 10; ++depth) {
                used += std::snprintf(callers + used, sizeof(callers) - used, " %llx",
                                      static_cast<unsigned long long>(ret - ImageBase));
                if (used >= int(sizeof(callers)) - 20 || (frame & 7) || frame < r->rsp ||
                    frame - r->rsp > 0x100000) break;
                const auto* words = reinterpret_cast<const u64*>(frame);
                ret = words[1];
                frame = words[0];
            }
            std::printf("Hit collector over the cap: %llu dropped in total; hit %g %g %g %g / %g %g "
                        "%g %g; callers%s\\n", static_cast<unsigned long long>(total), f[0], f[1], f[2],
                        f[3], f[4], f[5], f[6], f[7], callers);
        }
    }
    if (total == 1) {
"""),
):
    assert source.count(old) == 1, "hit collector report"
    source = source.replace(old, new)
hooks.write_text(source)
print("iOS: hits dropped past the collector cap are reported")

# Build 61: the hit collector's push_back is hooked, and every call built the full register
# snapshot (16 ymm copied in and out) although the hook uses four integer registers. A hooked
# recompiled function can now name an integer-only handler; what the hook does is unchanged.
# tests/hook_fast_path.c checks both paths against each other.
recomp = runtime / "bbcpu/src/cpu/recomp.c"
source = recomp.read_text()
for old, new in (
    ("typedef struct { uint64_t entry, trap; RcFn fn; } Hooked;\n",
     """typedef void (*GprHook)(uint64_t *r);
typedef struct { uint64_t entry, trap; RcFn fn; GprHook gpr; } Hooked;
static struct { uint64_t entry; GprHook gpr; } gpr_hooks[HOOKED_MAX];
static int gpr_hook_count;
"""),
    ("    const Hooked *h = &hooked[i];\n    BbGuestRegs regs;\n",
     """    const Hooked *h = &hooked[i];
    if (h->gpr) { /* r[] in encoding order; the handler does not move rip */
        h->gpr(cpu->r);
        cpu->rip = h->entry;
        h->fn(cpu);
        return;
    }
    BbGuestRegs regs;
"""),
    ("        hooked[hooked_count] = (Hooked){entry, trap, fn};\n",
     """        GprHook gpr = NULL;
        for (int g = 0; g < gpr_hook_count; ++g)
            if (gpr_hooks[g].entry == entry) gpr = gpr_hooks[g].gpr;
        hooked[hooked_count] = (Hooked){entry, trap, fn, gpr};
"""),
    ("/* The wrapper for a function at `entry`",
     """/* Before bbcpu_recomp_load. The trap handler stays for the function run by the translator. */
void bbcpu_set_gpr_hook(uint64_t entry, GprHook fn) {
    if (gpr_hook_count < HOOKED_MAX) {
        gpr_hooks[gpr_hook_count].entry = entry;
        gpr_hooks[gpr_hook_count++].gpr = fn;
    }
}

/* The wrapper for a function at `entry`"""),
):
    assert source.count(old) == 1, "integer-only hook"
    source = source.replace(old, new)
recomp.write_text(source)

source = hooks.read_text()
for old, new in (
    ("void __attribute__((sysv_abi)) HitPushBackHook(u64, const Core::GuestRegisterSnapshot* r) {\n",
     "void HitPushBackRegisters(u64& rdi, u64 rsi, u64 rbp, u64 rsp) {\n"),
    ("    const auto* array = reinterpret_cast<const u8*>(r->rdi);\n",
     "    const auto* array = reinterpret_cast<const u8*>(rdi);\n"),
    ("    const_cast<Core::GuestRegisterSnapshot*>(r)->rdi = reinterpret_cast<u64>(&scratch);\n",
     "    rdi = reinterpret_cast<u64>(&scratch);\n"),
    ("if (r->rsi) std::memcpy(f, reinterpret_cast<const void*>(r->rsi), sizeof(f));",
     "if (rsi) std::memcpy(f, reinterpret_cast<const void*>(rsi), sizeof(f));"),
    ("u64 frame = r->rbp, ret = *reinterpret_cast<const u64*>(r->rsp);",
     "u64 frame = rbp, ret = *reinterpret_cast<const u64*>(rsp);"),
    ("frame < r->rsp ||\n                    frame - r->rsp > 0x100000) break;",
     "frame < rsp ||\n                    frame - rsp > 0x100000) break;"),
    ("// An invalid character id (0x8000000000000000) in",
     """void __attribute__((sysv_abi)) HitPushBackHook(u64, const Core::GuestRegisterSnapshot* r) {
    auto* regs = const_cast<Core::GuestRegisterSnapshot*>(r);
    HitPushBackRegisters(regs->rdi, regs->rsi, regs->rbp, regs->rsp);
}
/// bbcpu's integer-only path (r[] in encoding order: rdx 2, rsp 4, rbp 5, rsi 6, rdi 7).
void HitPushBackGpr(std::uint64_t* r) {
    u64 rdi = r[7];
    HitPushBackRegisters(rdi, r[6], r[5], r[4]);
    r[7] = rdi;
}

// An invalid character id (0x8000000000000000) in"""),
    ('    const char* hits = install("BB_FIX_HIT_COLLECTOR", HitPushBack, HitPushBackEntry, HitPushBackHook);\n',
     '''    const char* hits = install("BB_FIX_HIT_COLLECTOR", HitPushBack, HitPushBackEntry, HitPushBackHook);
    if (std::strcmp(hits, "on") == 0) bbcpu_set_gpr_hook(ImageBase + HitPushBack, HitPushBackGpr);
'''),
    ('#include "cpu/bbcpu.h"\n',
     '#include "cpu/bbcpu.h"\nextern "C" void bbcpu_set_gpr_hook(std::uint64_t entry, void (*fn)(std::uint64_t*));\n'),
):
    assert source.count(old) == 1, "hit collector integer path"
    source = source.replace(old, new)
hooks.write_text(source)
print("iOS: the hit collector hook runs without the full register snapshot")

# Build 62: the overflow drops some 400 thousand hits a second, far too few for the hook to be the
# cost. Split the time of an overflowing collection: first hit to the cap, cap to the last dropped
# hit (both the query), and last dropped hit to the next collection (what the game does with them).
source = hooks.read_text()
for old, new in (
    ("    if (size < cap && (data || size == 0)) {\n        return;\n    }\n",
     """    using Clock = std::chrono::steady_clock;
    static thread_local Clock::time_point begin{}, capped{}, dropped_at{};
    static thread_local u64 collections = 0, overflowed = 0;
    static thread_local double fill_ms = 0, over_ms = 0, after_ms = 0;
    static thread_local bool over = false;
    if (size == 0) {
        const auto now = Clock::now();
        if (over) { // the collection that overflowed is done
            over = false;
            ++overflowed;
            fill_ms += std::chrono::duration<double, std::milli>(capped - begin).count();
            over_ms += std::chrono::duration<double, std::milli>(dropped_at - capped).count();
            after_ms += std::chrono::duration<double, std::milli>(now - dropped_at).count();
        }
        begin = now;
        ++collections;
    }
    if (size < cap && (data || size == 0)) {
        return;
    }
    dropped_at = Clock::now();
    if (!over) {
        over = true;
        capped = dropped_at;
    }
"""),
    ("    static thread_local std::chrono::steady_clock::time_point last{};\n",
     """    static thread_local std::chrono::steady_clock::time_point last{};
    static thread_local u64 reported_collections = 0;
"""),
    ("                        f[3], f[4], f[5], f[6], f[7], callers);\n",
     """                        f[3], f[4], f[5], f[6], f[7], callers);
            std::printf("Hit collector timing: %llu collections since the last report, %llu of them "
                        "overflowed: %.0f ms to the cap, %.0f ms past it, %.0f ms after; current one "
                        "%.0f ms old\\n",
                        static_cast<unsigned long long>(collections - reported_collections),
                        static_cast<unsigned long long>(overflowed), fill_ms, over_ms, after_ms,
                        std::chrono::duration<double, std::milli>(now - begin).count());
            reported_collections = collections;
            overflowed = 0;
            fill_ms = over_ms = after_ms = 0;
"""),
):
    assert source.count(old) == 1, "hit collector timing"
    source = source.replace(old, new)
hooks.write_text(source)
print("iOS: the hit collector reports where an overflowing collection's time goes")

# Build 64: dynamic scene resolution and loader thread priority.
def swap(path, old, new, label):
    source = path.read_text()
    assert source.count(old) == 1, label
    path.write_text(source.replace(old, new))

vulkan = runtime / "gpu/shadps4/video_core/renderer_vulkan"
(vulkan / "bb_dynres.h").write_text((root / "native/dynres.h").read_text())

# The proxies stand in for targets of the patched scene size (1436x660 here), not only 1920x1080.
scene_h = vulkan / "vk_scene_resolution.h"
swap(scene_h, "    bool Reduced() const { return size != SceneResolution::Size{}; }\n",
     """    bool Reduced() const { return size != base; }
    /// The size of the game's scene targets; set once, before any proxy exists.
    void SetBase(SceneResolution::Size next) { base = size = next; }
    SceneResolution::Size Base() const { return base; }
""", "dynres: Reduced")
swap(scene_h, "    SceneResolution::Size size;\n",
     "    SceneResolution::Size size;\n    SceneResolution::Size base;\n", "dynres: base member")
scene_cpp = vulkan / "vk_scene_resolution.cpp"
swap(scene_cpp, """static u32 SizeDivisor(const VideoCore::ImageInfo& i, SceneResolution::Size scene) {
    if (i.size.width == 1920 && i.size.height == 1080) return 1;
    if (i.size.width == 960 && i.size.height == 540 && scene.width % 2 == 0 &&
""", """static u32 SizeDivisor(const VideoCore::ImageInfo& i, SceneResolution::Size scene,
                       SceneResolution::Size base) {
    if (i.size.width == base.width && i.size.height == base.height) return 1;
    if (i.size.width == base.width / 2 && i.size.height == base.height / 2 && scene.width % 2 == 0 &&
""", "dynres: SizeDivisor")
swap(scene_cpp, "    const u32 div = SizeDivisor(i, size);\n",
     "    const u32 div = SizeDivisor(i, size, base);\n", "dynres: Eligible")
swap(scene_cpp, "return image.info.size.width == 1920 && image.info.size.height == 1080 && Eligible(image);",
     "return image.info.size.width == base.width && image.info.size.height == base.height &&\n"
     "           Eligible(image);", "dynres: EligibleScene")
swap(scene_cpp, "std::max(1u, SizeDivisor(image.info, size));",
     "std::max(1u, SizeDivisor(image.info, size, base));", "dynres: ProxySize")

rasterizer = vulkan / "vk_rasterizer.cpp"
swap(rasterizer, "    push_data.scene_size = reduced ? SceneResolution::Pack(scene_targets->Size()) : 0;\n",
     """    // Shaders turn FragCoord back into the game's pixels as value * (1920x1080 / scene_size).
    push_data.scene_size = 0;
    if (reduced) {
        const auto raster = scene_targets->Size(), base = scene_targets->Base();
        push_data.scene_size = SceneResolution::Pack(
            {(1920u * raster.width + base.width / 2) / base.width,
             (1080u * raster.height + base.height / 2) / base.height});
    }
""", "dynres: scene_size")
swap(rasterizer, "        target_scale = {float(size.width) / 1920.0f, float(size.height) / 1080.0f};\n",
     """        const auto base = scene_targets->Base();
        target_scale = {float(size.width) / float(base.width),
                        float(size.height) / float(base.height)};
""", "dynres: target_scale")

upscaler_h = vulkan / "vk_temporal_upscaler.h"
swap(upscaler_h, "class TemporalUpscaler {\n", "class TemporalUpscaler {\n    bool dynres = false;\n"
     "    BbDynRes dynres_state;\n", "dynres: members")
source = upscaler_h.read_text()
assert source.count("#pragma once\n") == 1
upscaler_h.write_text(source.replace(
    "#pragma once\n", '#pragma once\n#include "video_core/renderer_vulkan/bb_dynres.h"\n'))
upscaler = vulkan / "vk_temporal_upscaler.cpp"
swap(upscaler, "    const bool changed = output_changed ||", "    bool changed = output_changed ||",
     "dynres: changed")
swap(upscaler, "    // Scene depth copied into the output-size UI depth by a blit (depth aspect).\n",
     """    if (const char* env = std::getenv("BB_IOS_DYNRES");
        scaled_session && env && *env == '1') {
        dynres = true;
        // The game allocates its scene targets with the width and height rounded up to 4.
        scene_targets.SetBase({(render_width + 3) & ~3u, (render_height + 3) & ~3u});
        std::printf("Dynamic resolution: on, up to %ux%u\\n", render_width, render_height);
    }
    // Scene depth copied into the output-size UI depth by a blit (depth aspect).
""", "dynres: constructor")
swap(upscaler, "    return !scaled_session && scene_targets.Reduced() && !done_this_frame;\n",
     "    return (!scaled_session || dynres) && scene_targets.Reduced() && !done_this_frame;\n",
     "dynres: RasterScaling")
swap(upscaler, """        render_height = scene_targets.Size().height;
    }
    BbSettings::Get().active_render_width""", """        render_height = scene_targets.Size().height;
    } else if (dynres) {
        const auto base = scene_targets.Base();
        int percent = 100;
        if (active && bb_ios_gpu_busy_total) percent = dynres_state.Tick(bb_ios_gpu_busy_total());
        SceneResolution::Size next = base;
        if (percent != 100) next = {(base.width * percent / 100) & ~1u,
                                    (base.height * percent / 100) & ~1u};
        if (scene_targets.SetSize(next)) changed = true; // restart motion history
        if (++dynres_frames % 300 == 0) {
            std::printf("Dynamic resolution: raster %ux%u (%d%%), GPU %.1f ms a frame\\n",
                        scene_targets.Size().width, scene_targets.Size().height, percent,
                        dynres_state.window_ms);
        }
    }
    BbSettings::Get().active_render_width""", "dynres: frame start")
swap(upscaler, "    const auto [w, h] = SceneSize(iw, ih);\n    const u32 ow = target_width, oh = target_height;\n",
     """    auto scene_size = SceneSize(iw, ih);
    const bool proxies = !scaled_session ||
        (dynres && scene_targets.Reduced() && scene_targets.EligibleScene(color) &&
         scene_targets.Eligible(depth));
    if (scaled_session && proxies) {
        const auto raster = scene_targets.Size(), base = scene_targets.Base();
        scene_size = {scene_size[0] * raster.width / base.width,
                      scene_size[1] * raster.height / base.height};
    }
    const auto [w, h] = scene_size;
    const u32 ow = target_width, oh = target_height;
""", "dynres: RunScaled size")
swap(upscaler, "    u32 source_width = iw, source_height = ih;\n    if (!scaled_session) {\n",
     "    u32 source_width = iw, source_height = ih;\n    if (proxies) {\n", "dynres: RunScaled proxies")
swap(upscaler, "        source_width = w;\n        source_height = h;\n",
     "        source_width = scene_targets.Size().width;\n"
     "        source_height = scene_targets.Size().height;\n", "dynres: source size")
swap(upscaler_h, "    bool dynres = false;\n",
     "    bool dynres = false;\n    unsigned dynres_frames = 0;\n", "dynres: frames")
source = upscaler.read_text()
anchor = '#include "bbport_settings.h"\n'
assert source.count(anchor) == 1
upscaler.write_text(source.replace(anchor, anchor +
    '// native/lifecycle.m: total GPU busy time in seconds; absent outside the iOS app.\n'
    'extern "C" double bb_ios_gpu_busy_total(void) __attribute__((weak));\n'))

# Guest threads all start as user-interactive. Resource loaders can wait behind the frame's threads.
swap(runtime / "src/runtime_thread.c", "    bb_game_thread_priority();\n    attach(t);\n",
     """    bb_game_thread_priority();
#ifdef __APPLE__
    if (!strncmp(t->name,"Core.Res",8)) pthread_set_qos_class_self_np(QOS_CLASS_USER_INITIATED,0);
#endif
    attach(t);
""", "loader thread priority")
print("iOS: dynamic scene resolution; resource loader threads at user-initiated priority")

# Build 65: the overflowing query's hits lie all over the map, which points at a bad query input.
# The game's query wrappers build it on their stacks, so print those locals (12 times at most).
swap(hooks, "            reported_collections = collections;\n",
     """            static std::atomic<int> dumps{0};
            if (dumps.fetch_add(1, std::memory_order_relaxed) < 12) {
                u64 fp = rbp, pc = *reinterpret_cast<const u64*>(rsp);
                for (int depth = 0; depth < 10; ++depth) {
                    if ((fp & 7) || fp < rsp || fp - rsp > 0x100000) break;
                    const u64 at = pc - ImageBase;
                    if ((at == 0xb5c66a || at == 0xb213c0 || at == 0x11c69b7) && fp - rsp >= 0x200) {
                        const auto* locals = reinterpret_cast<const std::uint32_t*>(fp - 0x200);
                        for (int row = 0; row < 16; ++row) {
                            const auto* w = locals + row * 8;
                            std::printf("Hit query %llx -%x: %08x %08x %08x %08x %08x %08x %08x %08x\\n",
                                        static_cast<unsigned long long>(at), 0x200 - row * 32, w[0], w[1],
                                        w[2], w[3], w[4], w[5], w[6], w[7]);
                        }
                    }
                    const auto* words = reinterpret_cast<const u64*>(fp);
                    pc = words[1];
                    fp = words[0];
                }
            }
            reported_collections = collections;
""", "hit query locals")
print("iOS: an overflowing query's inputs are printed")

# Build 67: cheaper bookkeeping per dropped hit, and a read-only NaN probe of the query's call
# chain. The guest-visible behavior of the hook is the upstream fix unchanged
# (scripts/test-hook-fast-path.sh compares the two).
(runtime / "gpu/shim/bb_nan_probe.h").write_text((root / "native/nan_probe.h").read_text())
source = hooks.read_text()
first = source.index("struct alignas(16) ScratchArray {")
last = source.index("void __attribute__((sysv_abi)) HitPushBackHook(")
assert source.count("struct alignas(16) ScratchArray {") == 1 and first < last, "hit collector body"
source = source[:first] + (root / "native/hit_collector.h").read_text() + source[last:]
anchor = '#include "cpu/bbcpu.h"\n'
assert source.count(anchor) == 1, "probe include"
hooks.write_text(source.replace(anchor, anchor + '#include "bb_nan_probe.h"\n'))
print("iOS: cheaper dropped hits; NaN probe of overflowing and ordinary hit queries")
