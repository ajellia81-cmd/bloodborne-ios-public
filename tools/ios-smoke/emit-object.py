#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Emit only the checked-in synthetic fixture using the LLVM C API."""
import argparse
import ctypes as c
import os
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
POINTER = c.c_void_p
STRING = c.c_char_p


def emit(library, triple, output):
    llvm = c.CDLL(library)

    def api(name, result, *arguments):
        fn = getattr(llvm, "LLVM" + name)
        fn.restype = result
        fn.argtypes = arguments
        return fn

    arch = "AArch64" if triple.startswith(b"arm64") else "X86"
    for component in ("TargetInfo", "Target", "TargetMC", "AsmPrinter"):
        api("Initialize" + arch + component, None)()

    target, error, module = POINTER(), STRING(), POINTER()
    out_error = c.POINTER(STRING)
    get_target = api("GetTargetFromTriple", c.c_int, STRING, c.POINTER(POINTER), out_error)
    if get_target(triple, c.byref(target), c.byref(error)):
        raise RuntimeError(error.value.decode())
    create = api("CreateTargetMachine", POINTER, POINTER, STRING, STRING, STRING,
                 c.c_int, c.c_int, c.c_int)
    machine = create(target, triple, b"generic", b"", 2, 2, 0)  # default optimization, PIC
    if not machine:
        raise RuntimeError("LLVM could not create the target machine")
    context = api("ContextCreate", POINTER)()
    ir = (HERE / "guest-unit.ll").read_bytes()
    buffer = api("CreateMemoryBufferWithMemoryRangeCopy", POINTER, STRING, c.c_size_t, STRING)(
        ir, len(ir), b"guest-unit.ll")
    parse = api("ParseIRInContext", c.c_int, POINTER, POINTER, c.POINTER(POINTER), out_error)
    if parse(context, buffer, c.byref(module), c.byref(error)):
        raise RuntimeError(error.value.decode())
    api("SetTarget", None, POINTER, STRING)(module, triple)
    layout = api("CreateTargetDataLayout", POINTER, POINTER)(machine)
    api("SetModuleDataLayout", None, POINTER, POINTER)(module, layout)
    emit_file = api("TargetMachineEmitToFile", c.c_int, POINTER, POINTER, STRING, c.c_int, out_error)
    if emit_file(machine, module, os.fsencode(output), 1, c.byref(error)):
        raise RuntimeError(error.value.decode())


def verify_ios(data):
    magic, cpu, _, kind, count, size, _, _ = struct.unpack_from("<8I", data)
    if (magic, cpu, kind) != (0xFEEDFACF, 0x0100000C, 1):
        raise ValueError("expected an ARM64 Mach-O object")
    offset = 32
    end = offset + size
    if end > len(data):
        raise ValueError("truncated load commands")
    platform = None
    for _ in range(count):
        command, length = struct.unpack_from("<II", data, offset)
        if length < 8 or offset + length > end:
            raise ValueError("invalid load command size")
        if command == 0x32 and length >= 24:  # LC_BUILD_VERSION
            platform, minimum = struct.unpack_from("<II", data, offset + 8)
            if minimum != 26 << 16:
                raise ValueError("unexpected minimum iOS version")
        offset += length
    if platform != 2 or offset != end:
        raise ValueError("expected an iPhoneOS device target")
    for symbol in (b"_bbr_abi_version", b"_bbr_unit_count", b"_bbr_units"):
        if symbol + b"\0" not in data:
            raise ValueError(f"missing ABI fixture symbol {symbol!r}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--llvm", required=True, help="path to libLLVM shared library")
    parser.add_argument("--host-fixture", action="store_true", help="emit x86-64 Linux for the ABI run")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    triple = b"x86_64-unknown-linux-gnu" if args.host_fixture else b"arm64-apple-ios26.0"
    emit(args.llvm, triple, args.output)
    if not args.host_fixture:
        verify_ios(args.output.read_bytes())
        print("PASS: ARM64 iPhoneOS 26 Mach-O object and fixture ABI symbols")


if __name__ == "__main__":
    main()
