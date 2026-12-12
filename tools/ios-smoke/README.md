# Android-derived iOS experiment

This game-free probe is based on Android revision
`307fbf99866d3675dea9099dc9c5ce3f0406ebd1`, whose Rebuild Tool pin is
`6ebb33b0c729a3942fddaa03965360c699d7d900`. It checks a synthetic unit against
the Android register layout and ABI-2 table shape. Its expected output is an
integer sum and a new guest instruction pointer. LLVM can emit the fixture as
an ARM64 iPhoneOS Mach-O object. The Apple job runs the same fixture on ARM64
macOS, links it for iPhoneOS, and compiles a standalone Metal kernel. No game
inputs, generated game machine code, saves or IPA are used by this job.

## Port boundary

| Component | Reuse or iOS work |
| --- | --- |
| CPU frontend and optimizer | Evaluate portable IR lowering, unit discovery and LLVM optimization passes from the pinned tool. The checked-in fixture tests layout only. |
| AOT output and host services | An iOS target needs a Darwin linker, Mach-O metadata and compatible host-call veneers. Android's ELF builder, ELF manifest reader, Linux signals/ucontext and NDK syscalls require separate implementations. Existing iOS AOT uses a different contract. Treat unit-table format, import semantics and fault handling as independent compatibility gates. |
| Android performance changes | Evaluate conservative compiler passes and batching independently. ThinLTO is a toolchain option. Hot-page tracking depends on VM and GPU coherence. Vulkan shader FMA changes need Metal image-correctness A/B tests. |
| Graphics | Use the existing native Metal work as a reference. Port renderer-facing interfaces, memory ownership, PSO creation and presentation. Adreno/Turnip, Vulkan-specific upscalers and Android frame generation are outside this experiment. |
| iOS host | Integrate controller and disconnected touch fallback, UIKit foreground/background, audio and haptics resume, Korean default, and the existing save format. Validate the save path on a disposable copy before migration. |

## Comparison after device integration

Use the iPhone 18 Pro Max at 2868 × 1320 output and match the baseline IPA's
actual internal scene size, aspect policy, settings and upscaler. Use the same
save and route, with frame generation disabled. Record a repeatable cold-cache
run and warm-cache run for each branch. Compare distinct frames presented,
frame-time percentiles and time above 33.33 ms, stalls above 100 ms, and thermal
state. Include the first vibration event and a background/foreground round trip.
A linked fixture does not establish runtime integration or real-device performance.

The Apple job also runs the synthetic host call with and without ThinLTO and
links both modes for iPhoneOS. The executable sizes reported by the job describe
the fixture only. A useful runtime A/B requires the real CPU and Metal targets,
identical settings, and paired frame-time captures on the phone.

The probe also loads a standalone fixture dylib on ARM64 macOS, tests that an
ABI mismatch is rejected, and links both the dylib and loader for iPhoneOS.
Running a bundled, appropriately signed dylib on an iPhone is a separate check.
