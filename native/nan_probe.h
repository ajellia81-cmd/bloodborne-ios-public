// Read-only look for default NaNs (what an invalid float operation produces) along a hit query's
// call chain: in each guest frame's own locals and in the first 128 bytes behind each pointer held
// there. Samples overflowing and ordinary queries alike, so a value that is always there (a fill
// pattern, stale stack data) can be told from one that only an overflowing query has.
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>
#ifdef __APPLE__
#include <mach/mach.h>
#else
#include <sys/uio.h>
#include <unistd.h>
#endif

namespace BbNanProbe {

/// A copy that fails instead of faulting on an unmapped address.
inline bool Read(std::uint64_t from, void* to, std::size_t size) {
#ifdef __APPLE__
    vm_size_t got = 0;
    return vm_read_overwrite(mach_task_self(), static_cast<vm_address_t>(from), size,
                             reinterpret_cast<vm_address_t>(to), &got) == KERN_SUCCESS && got == size;
#else
    iovec local{to, size}, remote{reinterpret_cast<void*>(from), size};
    return process_vm_readv(getpid(), &local, 1, &remote, 1, 0) == static_cast<ssize_t>(size);
#endif
}

inline bool IsDefaultNan(std::uint32_t word) { return word == 0x7fc00000u || word == 0xffc00000u; }

/// Appends up to `limit` offsets of NaN words, as the caller numbers them.
inline int List(char* out, int used, int size, const std::uint32_t* words, int count, int base,
                int limit) {
    int found = 0;
    for (int i = 0; i < count; ++i) {
        if (!IsDefaultNan(words[i])) continue;
        if (found++ < limit && used < size - 16) {
            used += std::snprintf(out + used, size - used, "%s%x", found == 1 ? "" : ",", base + i * 4);
        }
    }
    if (found > limit && used < size - 16) {
        used += std::snprintf(out + used, size - used, "(%d)", found);
    }
    return used;
}

inline bool HasNan(const std::uint32_t* words, int count) {
    for (int i = 0; i < count; ++i) {
        if (IsDefaultNan(words[i])) return true;
    }
    return false;
}

/// rbp and rsp as at the entry of a function called by the innermost guest frame.
inline void Report(const char* kind, int number, std::uint64_t image_base, std::uint64_t rbp,
                   std::uint64_t rsp) {
    std::uint64_t fp = rbp, low = rsp + 8, pc = 0;
    if (!Read(rsp, &pc, sizeof(pc))) return;
    int with_nan = 0, frames = 0;
    for (; frames < 10; ++frames) {
        if ((fp & 7) || fp <= low || fp - rsp > 0x100000) break;
        // This frame's own bytes, [low, fp), at most 1.5 KiB below fp.
        const std::uint64_t start = fp - low > 0x600 ? fp - 0x600 : (low + 3) & ~std::uint64_t{3};
        const int count = static_cast<int>((fp - start) / 4);
        std::uint32_t locals[0x180];
        if (!Read(start, locals, count * 4)) break;
        char line[700];
        int used = 0;
        if (HasNan(locals, count)) {
            used += std::snprintf(line, sizeof(line), " local+");
            used = List(line, used, sizeof(line), locals, count, 0, 12);
        }
        int pointers = 0;
        for (int i = 0; i + 1 < count && pointers < 8; ++i) {
            if ((start + i * 4) & 7) continue;
            std::uint64_t value;
            std::memcpy(&value, locals + i, sizeof(value));
            if (value < 0x100000000ull || value >= 0x800000000000ull || (value & 3)) continue;
            if (value >= rsp && value <= fp) continue; // its own stack: listed above
            std::uint32_t target[32];
            if (!Read(value, target, sizeof(target)) || !HasNan(target, 32)) continue;
            ++pointers;
            if (used < static_cast<int>(sizeof(line)) - 64) {
                used += std::snprintf(line + used, sizeof(line) - used, " [%x]%llx->+", i * 4,
                                      static_cast<unsigned long long>(value));
                used = List(line, used, sizeof(line), target, 32, 0, 6);
            }
        }
        if (used) {
            ++with_nan;
            std::printf("NaN probe %s %d: frame %llx (%d bytes)%s\n", kind, number,
                        static_cast<unsigned long long>(pc - image_base), count * 4, line);
        }
        std::uint64_t words[2];
        if (!Read(fp, words, sizeof(words))) break;
        low = fp + 16;
        fp = words[0];
        pc = words[1];
    }
    std::printf("NaN probe %s %d: %d frames, NaN seen in %d\n", kind, number, frames, with_nan);
}

/// Whether the chain passes through the return address at `offset`.
inline bool Through(std::uint64_t offset, std::uint64_t image_base, std::uint64_t rbp,
                    std::uint64_t rsp) {
    std::uint64_t fp = rbp, pc = 0;
    if (!Read(rsp, &pc, sizeof(pc))) return false;
    for (int depth = 0; depth < 10; ++depth) {
        if (pc - image_base == offset) return true;
        std::uint64_t words[2];
        if ((fp & 7) || fp < rsp || fp - rsp > 0x100000 || !Read(fp, words, sizeof(words))) break;
        fp = words[0];
        pc = words[1];
    }
    return false;
}

} // namespace BbNanProbe
