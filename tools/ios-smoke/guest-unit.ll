; SPDX-License-Identifier: GPL-2.0-or-later
; Synthetic unit using offsets pinned by cpu/guest_state.h. No game input.
@bbr_abi_version = constant i32 2
@bbr_unit_count = constant i64 1
@bbr_units = constant [1 x { i64, ptr }] [{ i64, ptr } { i64 4096, ptr @unit }]

define internal void @unit(ptr %state) {
  %rip = getelementptr i8, ptr %state, i64 24
  %rax = getelementptr i8, ptr %state, i64 32
  %rcx = getelementptr i8, ptr %state, i64 40
  %a = load i64, ptr %rax, align 8
  %b = load i64, ptr %rcx, align 8
  %sum = add i64 %a, %b
  store i64 %sum, ptr %rax, align 8
  store i64 4100, ptr %rip, align 8
  ret void
}
