#!/usr/bin/env python3
"""GPL-2.0-or-later: compatible upstream backports on the pinned API-4 runtime.
Sources: bloodborne-native/bloodborne-runtime commits named below.
Fail closed when patch context changes; never silently skip a backport.
"""
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[1]
runtime = root / "upstream-runtime"
for name in ("metal-single-region", "tess-state", "metal-encoder", "adaptive-time", "metal-playback", "raster-inputs", "compact-bindings", "slice-view-fast-path", "shared-kernel-pso", "frame-phase-times", "buffer-lookup", "image-lookup"):
    patch = root / "scripts" / "backports" / (name + ".patch")
    subprocess.run(["git", "-C", str(runtime), "apply", "--check", str(patch)], check=True)
    subprocess.run(["git", "-C", str(runtime), "apply", str(patch)], check=True)
    print("Applied upstream backport", name, flush=True)

# Distinct MRT specializations need not hold a single lock while Metal compiles.
shader = runtime / "gpu/shadps4/video_core/renderer_metal/mtl_compiled_shader.mm"
source = shader.read_text()
before = """    static std::mutex mutex;
    static std::map<std::pair<const void*, u64>, void*> functions;
    const u64 order = u64(mrt_order[0]) | (u64(mrt_order[1]) << 32);
    std::lock_guard lock{mutex};
    void*& made = functions[{library, order}];"""
after = """    using Key = std::pair<const void*, u64>;
    struct CacheBucket {
        std::mutex mutex;
        std::map<Key, void*> functions;
    };
    static CacheBucket buckets[32];
    struct RecentFunction {
        Key key{};
        void* function = nullptr;
    };
    static thread_local RecentFunction recent[16];
    const u64 order = u64(mrt_order[0]) | (u64(mrt_order[1]) << 32);
    const Key key{library, order};
    const auto hash = std::hash<const void*>{}(library);
    const u64 mixed = (hash >> 5) ^ (hash >> 13) ^ order ^ (order >> 32);
    auto& recent_entry = recent[(mixed ^ (mixed >> 9)) & 15u];
    if (recent_entry.function && recent_entry.key == key) {
        return recent_entry.function;
    }
    auto& bucket = buckets[mixed & 31u];
    std::lock_guard lock{bucket.mutex};
    void*& made = bucket.functions[key];"""
assert source.count(before) == 1
assert source.count("    return made;") == 1
shader.write_text(source.replace("#include <cstdio>", "#include <cstdio>\n#include <functional>")
                         .replace(before, after)
                         .replace("    return made;", "    recent_entry = {key, made};\n    return made;"))
