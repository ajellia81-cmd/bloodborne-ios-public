// SPDX-License-Identifier: GPL-2.0-or-later
#include "guest_state.h"

struct UnitEntry {
    uint64_t address;
    void (*run)(GuestState*);
};
static_assert(sizeof(UnitEntry) == 16);

#ifdef PROBE_DYNAMIC
#include <dlfcn.h>
#else
extern "C" {
extern const uint32_t bbr_abi_version;
extern const uint64_t bbr_unit_count;
extern const UnitEntry bbr_units[];
}
#endif

static int check_unit(const uint32_t* abi, const uint64_t* count, const UnitEntry* units) {
    if (!abi || !count || !units || *abi != 2 || *count != 1 || units[0].address != 4096 ||
        !units[0].run) return 2;
    GuestState state{};
    bbaot::ResetGuestState(state);
    state.rip = units[0].address;
    state.gregs[bbaot::RAX] = UINT64_MAX;
    state.gregs[bbaot::RCX] = 8;
    units[0].run(&state);
    return !(state.rip == 4100 && state.gregs[bbaot::RAX] == 7 && state.gregs[bbaot::RCX] == 8);
}

#ifdef PROBE_DYNAMIC
int main(int argc, char** argv) {
    if (argc != 2) return 3;
    void* library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) return 3;
    const int result = check_unit(static_cast<const uint32_t*>(dlsym(library, "bbr_abi_version")),
                                  static_cast<const uint64_t*>(dlsym(library, "bbr_unit_count")),
                                  static_cast<const UnitEntry*>(dlsym(library, "bbr_units")));
    dlclose(library);
    return result;
}
#else
int main() {
    return check_unit(&bbr_abi_version, &bbr_unit_count, bbr_units);
}
#endif
