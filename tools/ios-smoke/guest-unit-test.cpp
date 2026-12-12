// SPDX-License-Identifier: GPL-2.0-or-later
#include "guest_state.h"

struct UnitEntry {
    uint64_t address;
    void (*run)(GuestState*);
};
static_assert(sizeof(UnitEntry) == 16);

extern "C" {
extern const uint32_t bbr_abi_version;
extern const uint64_t bbr_unit_count;
extern const UnitEntry bbr_units[];
}

int main() {
    if (bbr_abi_version != 2 || bbr_unit_count != 1 || bbr_units[0].address != 4096) return 1;
    GuestState state{};
    bbaot::ResetGuestState(state);
    state.rip = bbr_units[0].address;
    state.gregs[bbaot::RAX] = UINT64_MAX;
    state.gregs[bbaot::RCX] = 8;
    bbr_units[0].run(&state);
    return !(state.rip == 4100 && state.gregs[bbaot::RAX] == 7 && state.gregs[bbaot::RCX] == 8);
}
