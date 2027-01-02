#!/usr/bin/env bash
# test-hook-fast-path.sh RUNTIME: tests/hook_fast_path.cpp against the patched runtime in RUNTIME,
# and against the hook of the pinned upstream commit RUNTIME is checked out at.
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
range='/^\/\/ A degenerate query/,/^\/\/ An invalid character id/p'
sed -n "$range" "$runtime/gpu/shim/bbport_guest_hooks.cpp" >"$work/hit_hook.inc"
mkdir "$work/upstream"
git -C "$runtime" show HEAD:gpu/shim/bbport_guest_hooks.cpp | sed -n "$range" >"$work/upstream/hit_hook.inc"
inc=(${extra[@]+"${extra[@]}"} -I"$work/bbcpu/src" -I"$z/include" -I"$runtime/gpu/shim" -I"$runtime/src")
shared=(-shared -fPIC)
clang -std=gnu11 -O2 "${shared[@]}" "${inc[@]}" "$root/tests/hook_fixture.c" -o "$work/fixture.so"
build() { # OUTPUT HOOK_DIRECTORY FLAGS...
    local out=$1 hook=$2
    shift 2
    clang++ -std=c++20 -O2 -I"$hook" "${inc[@]}" "$@" "$root/tests/hook_fast_path.cpp" \
        "$runtime/gpu/shim/bbport_guest_code_hooks.cpp" "$work/bbcpu/out/libbbcpu.a" \
        "$z/lib/libZydis.a" "$z/lib/libZycore.a" -lpthread -ldl -o "$out"
}
build "$work/test" "$work"
build "$work/test-upstream" "$work/upstream" -DFIXTURE_UPSTREAM
export BB_HIT_COLLECTOR_CAP=65536
run() { # MODE PATH CALLS OBSERVE
    local test=$work/test path=$2
    [[ $path == upstream ]] && test=$work/test-upstream path=full
    env FIXTURE_MODE="$1" ${4:+FIXTURE_OBSERVE=1} "$test" "$work/fixture.so" "$path" "$3" >"$work/$1-$2.txt"
}
for observe in 1 ""; do # with everything the caller sees compared, then timed without that
    for mode in capped repeated below; do
        calls=$([[ $mode == below ]] && echo 3000000 || echo 300000)
        for path in upstream full fast; do
            run "$mode" "$path" "$calls" "$observe"
            echo "== $mode $path${observe:+ observed}"
            grep -E "^(result|time|dropped)|Recompiled: [0-9]+ of" "$work/$mode-$path.txt" | sed 's/ (\/.*//'
        done
        for path in full fast; do
            diff <(grep ^result "$work/$mode-upstream.txt") <(grep ^result "$work/$mode-$path.txt")
        done
    done
done
echo "hook: same guest results as upstream on both paths"
