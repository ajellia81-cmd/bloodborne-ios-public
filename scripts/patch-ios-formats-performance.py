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
