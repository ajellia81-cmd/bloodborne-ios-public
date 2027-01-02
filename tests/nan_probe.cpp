// native/nan_probe.h on a hand-built call chain: it finds planted NaNs in a frame's locals and
// behind a pointer, survives an unmapped pointer, and writes nothing.
#include "nan_probe.h"
#include <cassert>

int main() {
    alignas(16) static std::uint32_t stack[512];
    static std::uint32_t object[32];
    object[3] = 0x7fc00000;
    // rsp: the return address; [rsp+8, fp0): the first frame's locals; then two more frames.
    const auto put = [&](int at, std::uint64_t value) { std::memcpy(stack + at, &value, 8); };
    const auto address = [&](int at) { return reinterpret_cast<std::uint64_t>(stack + at); };
    const std::uint64_t base = 0x400000000ull;
    put(0, base + 0x111);
    stack[4] = 0xffc00000;
    stack[5] = 0x7fffffff; // a mask, not a NaN an operation produces
    put(8, reinterpret_cast<std::uint64_t>(object));
    put(10, 0x7ffffff00000ull); // unmapped
    put(100, address(200));
    put(102, base + 0x222);
    put(200, 0);
    put(202, 0);
    static std::uint32_t before[512];
    std::memcpy(before, stack, sizeof(stack));
    assert(BbNanProbe::Through(0x222, base, address(100), address(0)));
    assert(!BbNanProbe::Through(0x333, base, address(100), address(0)));
    BbNanProbe::Report("test", 0, base, address(100), address(0));
    assert(std::memcmp(before, stack, sizeof(stack)) == 0);
}
