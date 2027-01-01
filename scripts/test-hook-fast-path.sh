#!/usr/bin/env bash
# test-hook-fast-path.sh RUNTIME: tests/hook_fast_path.cpp against the patched runtime in RUNTIME.
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
runtime=$(cd -- "$1" && pwd)
work=$(mktemp -d)
cp -R "$runtime/bbcpu" "$work/bbcpu"
# bbcpu is on by itself on Apple; elsewhere its header asks for BB_HAVE_BBCPU.
extra=()
[[ $(uname -s) == Darwin ]] || extra=(-D_GNU_SOURCE -DBB_HAVE_BBCPU=1 -Wno-error -mcx16)
sed -i.bak "s/-Wno-unused-parameter /-Wno-unused-parameter ${extra[*]:-} /" "$work/bbcpu/build.sh"
(cd "$work/bbcpu" && CC=clang bash build.sh >"$work/bbcpu.log" 2>&1) || { tail -30 "$work/bbcpu.log"; exit 1; }
z="$work/bbcpu/deps"
sed -n '/^\/\/ A degenerate query/,/^\/\/ An invalid character id/p' "$runtime/gpu/shim/bbport_guest_hooks.cpp" >"$work/hit_hook.inc"
inc=(${extra[@]+"${extra[@]}"} -I"$work" -I"$work/bbcpu/src" -I"$z/include" -I"$runtime/gpu/shim" -I"$runtime/src")
shared=(-shared -fPIC)
clang -std=gnu11 -O2 "${shared[@]}" "${inc[@]}" "$root/tests/hook_fixture.c" -o "$work/fixture.so"
clang++ -std=c++20 -O2 "${inc[@]}" "$root/tests/hook_fast_path.cpp" "$runtime/gpu/shim/bbport_guest_code_hooks.cpp" \
    "$work/bbcpu/out/libbbcpu.a" "$z/lib/libZydis.a" "$z/lib/libZycore.a" -lpthread -ldl -o "$work/test"
export BB_HIT_COLLECTOR_CAP=65536
for mode in capped below; do
    calls=$([[ $mode == capped ]] && echo 300000 || echo 3000000)
    for path in full fast; do
        FIXTURE_MODE=$mode "$work/test" "$work/fixture.so" "$path" "$calls" >"$work/$mode-$path.txt"
        echo "== $mode $path"; grep -E "^(result|time)|Recompiled: [0-9]+ of" "$work/$mode-$path.txt" | sed 's/ (\/.*//'
    done
    diff <(grep ^result "$work/$mode-full.txt") <(grep ^result "$work/$mode-fast.txt")
done
echo "hook fast path: same guest results on both paths"
